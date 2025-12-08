from erc3 import erc3 as dev, Erc3Client


class AssistantClient:
    def __init__(self, api: Erc3Client):
        self.api = api
        self.whoami = api.who_am_i()
