from dtos import Req_WhoAmI


class ApiClient:
    """Mocked api client, use as a reference for type signatures and in tests"""
    def whoami(self) -> Req_WhoAmI:
        ...

    def