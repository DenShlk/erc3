"""Code execution sandbox for store agent tasks."""
import io
import sys
import traceback
from typing import List, Optional

from erc3.store.client import StoreClient
from erc3.store.dtos import (
    Resp_ProductListPage,
    Resp_ViewBasket,
    Resp_AddProductToBasket,
    Resp_RemoveItemFromBasket,
    Resp_CheckoutBasket,
    Resp_ApplyCoupon,
    Resp_RemoveCoupon,
    ProductInfo,
)


class SandboxResult:
    """Result from executing code in the sandbox."""
    
    def __init__(self, stdout: str, exception: Optional[str] = None):
        self.stdout = stdout
        self.exception = exception
        self.success = exception is None


class CodeSandbox:
    """Sandbox for executing user code with store API functions."""
    
    def __init__(self, store_client: StoreClient):
        """Initialize sandbox with a store client.
        
        Args:
            store_client: The store client to use for API calls
        """
        self.store_client = store_client
        self._output_lines = []
    
    def _capture_print(self, *args, sep=' ', end='\n', file=None, flush=False):
        """Custom print function that captures output."""
        if file is None or file == sys.stdout:
            text = sep.join(str(arg) for arg in args) + end
            self._output_lines.append(text)
        else:
            # For other files, use original print
            print(*args, sep=sep, end=end, file=file, flush=flush)
    
    def _setup_environment(self) -> dict:
        """Set up the execution environment with store functions.
        
        Returns:
            Dictionary of names to make available in the sandbox
        """
        # Import types for type hints (already imported at module level, but make available)
        # Define store functions that wrap the client methods
        def list_products(offset: int = 0, limit: int = 0) -> Resp_ProductListPage:
            return self.store_client.list_products(offset=offset, limit=limit)
        
        def view_basket() -> Resp_ViewBasket:
            return self.store_client.view_basket()
        
        def add_product_to_basket(sku: str, quantity: int) -> Resp_AddProductToBasket:
            return self.store_client.add_product_to_basket(sku=sku, quantity=quantity)
        
        def remove_item_from_basket(sku: str = "", quantity: int = 0) -> Resp_RemoveItemFromBasket:
            return self.store_client.remove_item_from_basket(sku=sku, quantity=quantity)
        
        def checkout_basket() -> Resp_CheckoutBasket:
            return self.store_client.checkout_basket()
        
        def apply_coupon(coupon: str = "") -> Resp_ApplyCoupon:
            return self.store_client.apply_coupon(coupon=coupon)
        
        def remove_coupon() -> Resp_RemoveCoupon:
            return self.store_client.remove_coupon()
        
        def get_all_products(page_size: int = 3) -> List[ProductInfo]:
            all_products = []
            offset = 0
            
            while True:
                page = self.store_client.list_products(offset=offset, limit=page_size)
                if page.products:
                    all_products.extend(page.products)
                if page.next_offset is None or page.next_offset <= 0:
                    break
                offset = page.next_offset
            
            return all_products
        
        # Create environment with functions and types
        env = {
            'list_products': list_products,
            'get_all_products': get_all_products,
            'view_basket': view_basket,
            'add_product_to_basket': add_product_to_basket,
            'remove_item_from_basket': remove_item_from_basket,
            'checkout_basket': checkout_basket,
            'apply_coupon': apply_coupon,
            'remove_coupon': remove_coupon,
            'Resp_ProductListPage': Resp_ProductListPage,
            'Resp_ViewBasket': Resp_ViewBasket,
            'Resp_AddProductToBasket': Resp_AddProductToBasket,
            'Resp_RemoveItemFromBasket': Resp_RemoveItemFromBasket,
            'Resp_CheckoutBasket': Resp_CheckoutBasket,
            'Resp_ApplyCoupon': Resp_ApplyCoupon,
            'Resp_RemoveCoupon': Resp_RemoveCoupon,
            'ProductInfo': ProductInfo,
            '__builtins__': __builtins__.copy(),
        }
        
        # Override print in the environment
        env['print'] = self._capture_print
        
        return env
    
    def execute(self, code: str) -> SandboxResult:
        """Execute user code in the sandbox.
        
        Args:
            code: Python code string to execute
            
        Returns:
            SandboxResult with stdout and any exception
        """
        self._output_lines = []
        
        env = self._setup_environment()
        
        # Save original stdout
        # original_stdout = sys.stdout
        # original_print = __builtins__['print']
        
        try:
            # Redirect stdout to capture it
            # sys.stdout = io.StringIO()
            # __builtins__['print'] = self._capture_print
            
            # Execute the code
            exec(code, env)
            
            # Get any output that went to stdout directly
            # stdout_output = sys.stdout.getvalue()
            # if stdout_output:
            #     self._output_lines.append(stdout_output)
            
            # Combine all captured output
            stdout = ''.join(self._output_lines)
            
            return SandboxResult(stdout=stdout)
            
        except Exception as e:
            # Capture exception with traceback
            exc_type = type(e).__name__
            exc_msg = str(e)
            tb = traceback.format_exc()
            exception_str = f"{exc_type}: {exc_msg}\n{tb}"

            exception_str = exception_str.replace('C:\\Users\\densh\\PycharmProjects\\erc3\\', '\\sandbox\\')

            # Include any captured output before the exception
            stdout = ''.join(self._output_lines)
            
            return SandboxResult(stdout=stdout, exception=exception_str)
            
        # finally:
            # Restore original stdout and print
            # sys.stdout = original_stdout
            # __builtins__['print'] = original_print

