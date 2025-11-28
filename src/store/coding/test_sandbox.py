"""Tests for the code sandbox."""
import pytest
from dotenv import load_dotenv
from erc3 import ERC3, TaskInfo
from erc3.store.client import StoreClient

from erc3.base import ApiException

from .sandbox import CodeSandbox, SandboxResult

load_dotenv()


@pytest.fixture(scope="session")
def test_session():
    """Create a shared test session for all tests."""
    core = ERC3()
    res = core.start_session(
        benchmark="store",
        workspace="test",
        name="sandbox_test",
        architecture="test",
    )
    return core, res.session_id


def setup_sandbox(core: ERC3, session_id: str, task_index: int = 0, start_task: bool = True) -> tuple[CodeSandbox, TaskInfo]:
    """Helper to set up a sandbox with a task.
    
    Args:
        core: ERC3 core instance
        session_id: Session ID to use
        task_index: Index of task to use (default 0)
        start_task: Whether to start the task (default True)
        
    Returns:
        Tuple of (sandbox, task)
    """
    status = core.session_status(session_id)
    if not status.tasks or len(status.tasks) <= task_index:
        pytest.skip(f"No task available at index {task_index} in test session")
    
    task = status.tasks[task_index]
    if start_task:
        try:
            core.start_task(task)
        except ApiException as e:
            # Task may already be started from a previous test
            if "already in progress" not in str(e):
                raise
    store_client = core.get_store_client(task)
    
    sandbox = CodeSandbox(store_client)
    return sandbox, task


def test_sandbox_basic_execution(test_session):
    """Test basic code execution in sandbox."""
    core, session_id = test_session
    sandbox, _ = setup_sandbox(core, session_id, start_task=False)
    
    # Execute simple code
    code = """
print("Hello from sandbox")
result = 2 + 2
print(f"Result: {result}")
"""
    
    result = sandbox.execute(code)
    
    assert result.success
    assert result.exception is None
    assert "Hello from sandbox" in result.stdout
    assert "Result: 4" in result.stdout


def test_sandbox_list_products(test_session):
    """Test calling list_products function."""
    core, session_id = test_session
    sandbox, _ = setup_sandbox(core, session_id)
    
    code = """
products = list_products(offset=0, limit=3)
print(f"Found {len(products.products or [])} products")
if products.products:
    print(f"First product: {products.products[0].name}")
"""
    
    result = sandbox.execute(code)
    
    assert result.success
    assert result.exception is None
    assert "Found" in result.stdout


def test_sandbox_view_basket(test_session):
    """Test calling view_basket function."""
    core, session_id = test_session
    sandbox, _ = setup_sandbox(core, session_id)
    
    code = """
basket = view_basket()
print(f"Basket subtotal: {basket.subtotal}")
print(f"Basket total: {basket.total}")
print(f"Items: {len(basket.items or [])}")
"""
    
    result = sandbox.execute(code)
    
    assert result.success
    assert result.exception is None
    assert "Basket subtotal" in result.stdout
    assert "Basket total" in result.stdout


def test_sandbox_add_product(test_session):
    """Test adding a product to basket."""
    core, session_id = test_session
    sandbox, _ = setup_sandbox(core, session_id)
    
    code = """
# First list products to get a SKU
products = list_products(offset=0, limit=1)
if products.products:
    sku = products.products[0].sku
    print(f"Adding product: {sku}")
    result = add_product_to_basket(sku=sku, quantity=1)
    print(f"Added to basket. Line count: {result.line_count}, Item count: {result.item_count}")
else:
    print("No products available")
"""
    
    result = sandbox.execute(code)
    
    assert result.success
    assert result.exception is None


def test_sandbox_exception_handling(test_session):
    """Test that exceptions are properly captured."""
    core, session_id = test_session
    sandbox, _ = setup_sandbox(core, session_id)
    
    code = """
print("Before error")
x = 1 / 0
print("After error")
"""
    
    result = sandbox.execute(code)
    
    assert not result.success
    assert result.exception is not None
    assert "ZeroDivisionError" in result.exception
    assert "Before error" in result.stdout
    assert "After error" not in result.stdout


def test_sandbox_multiple_operations(test_session):
    """Test multiple store operations in sequence."""
    core, session_id = test_session
    sandbox, _ = setup_sandbox(core, session_id)
    
    code = """
print("Starting operations...")
products = list_products(offset=0, limit=2)
print(f"Listed {len(products.products or [])} products")

basket = view_basket()
print(f"Initial basket total: {basket.total}")

if products.products:
    sku = products.products[0].sku
    add_product_to_basket(sku=sku, quantity=1)
    print(f"Added {sku} to basket")
    
    basket_after = view_basket()
    print(f"Basket total after add: {basket_after.total}")
"""
    
    result = sandbox.execute(code)
    
    assert result.success
    assert result.exception is None
    assert "Starting operations" in result.stdout
    assert "Listed" in result.stdout
    assert "Initial basket total" in result.stdout


def test_sandbox_all_api_functions(test_session):
    """Test all API functions in sequence."""
    core, session_id = test_session
    sandbox, _ = setup_sandbox(core, session_id, task_index=1)
    
    code = """
print("Testing all API functions...")

# 1. List products
products = list_products(offset=0, limit=3)
print(f"Listed {len(products.products or [])} products")

# 2. View basket (initial state)
basket = view_basket()
print(f"Initial basket total: {basket.total}")

# 3. Add product to basket (using df-premium SKU)
sku = "df-premium"
add_result = add_product_to_basket(sku=sku, quantity=1)
print(f"Added {sku}: {add_result.item_count} items")

# 4. View basket after add
basket_after_add = view_basket()
print(f"Basket after add: {basket_after_add.total}")

# 5. Apply coupon (DOGGY10)
apply_coupon("DOGGY10")

# 6. View basket with/without coupon
basket_with_coupon = view_basket()
print(f"Basket: total={basket_with_coupon.total}, discount={basket_with_coupon.discount}")

# 7. Remove coupon (if any was applied)
remove_coupon()

# 9. Remove item from basket
remove_result = remove_item_from_basket(sku=sku, quantity=1)
print(f"Removed item: {remove_result.item_count} items remaining")

# 10. View basket after removal
basket_after_remove = view_basket()
print(f"Basket after remove: {basket_after_remove.total}")

# 11. Add product again for checkout
add_product_to_basket(sku=sku, quantity=1)
print(f"Re-added {sku} for checkout")

# 12. Checkout basket
checkout_result = checkout_basket()
print(f"Checkout completed: {len(checkout_result.items)} items, total={checkout_result.total}")

# 13. get_all_products 
all_products = get_all_products(page_size=3)
print(f"Total products: {len(all_products)}")
"""
    
    result = sandbox.execute(code)
    
    assert result.success
    assert result.exception is None
    assert "Testing all API functions" in result.stdout
    assert "Listed" in result.stdout
    assert "Added df-premium" in result.stdout
    assert "Removed item" in result.stdout
    assert "Checkout completed" in result.stdout
    assert "Total products: 3" in result.stdout

