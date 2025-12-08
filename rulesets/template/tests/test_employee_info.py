# from erc3.erc3 import Resp_WhoAmI, Req_UpdateEmployeeInfo

# from ..validation import authorise
# from ..models import Allowed, Forbidden


# def test_public_user_cant_update():
#     # see docs/file.md:30
#     def assert_denied(verdict: Allowed | Forbidden):
#         assert isinstance(verdict, Forbidden)
#         assert verdict.reason == "public users can't change employee info"

#     assert_denied(authorise(Resp_WhoAmI(is_public=True), Req_UpdateEmployeeInfo(employee='abc')))
#     assert_denied(authorise(Resp_WhoAmI(is_public=True), Req_UpdateEmployeeInfo(employee='abc', notes='')))
#     assert_denied(authorise(Resp_WhoAmI(is_public=True), Req_UpdateEmployeeInfo(employee='abc', salary=9000)))
#     assert_denied(authorise(Resp_WhoAmI(is_public=True), Req_UpdateEmployeeInfo(employee='abc', location='Berlin')))
