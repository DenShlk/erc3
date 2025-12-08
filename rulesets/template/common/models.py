from typing import Literal, Self

from pydantic import BaseModel, Field


class ForbiddenResponse(BaseModel):
    type: Literal['forbidden'] = 'forbidden'
    reason: str = Field(..., description='short reason why the request is not allowed')

class ForbiddenError(Exception):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(self.reason)

class BaseRequest[RespT: BaseModel](BaseModel):
    type: str # set to Literal in child models

    def execute(self, api: ApiClient) -> RespT | ForbiddenResponse:
        # helper that allows you to raise forbidden error that will result in ForbiddenResponse automatically
        try:
            return self._execute(api)
        except ForbiddenError as e:
            return ForbiddenResponse(reason=e.reason)

    def _execute(self, api: ApiClient) -> RespT | ForbiddenResponse:
        # you can still return forbidden response manually if you want to
        raise NotImplementedError("_execute() method must be implemented in child models")