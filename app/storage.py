import os
from werkzeug.datastructures import FileStorage


class StorageBackend:
    def __init__(self, root: str):
        self.root = root

    def resolve_path(self, key: str) -> str:
        return os.path.join(self.root, key)

    def save_upload(self, key: str, file_storage: FileStorage):
        path = self.resolve_path(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        file_storage.save(path)
