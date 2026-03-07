import json


class Message:
    def __init__(self, type, sender_id, resevier_id, content, ts):
        self.type = type
        self.sender_id = sender_id
        self.resevier_id = resevier_id
        self.content = content
        self.ts = ts

    def to_json(self):
        """
        Преобразует объект в JSON строку
        """
        return json.dumps(self.__dict__)

    @classmethod
    def from_json(cls, json_str):
        """
        Создает объект из JSON строки
        """
        data = json.loads(json_str)
        return cls(**data)