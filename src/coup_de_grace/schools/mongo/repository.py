from pymongo import MongoClient, ReplaceOne


class Repository:
    _instance = None

    def __new__(cls, uri):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance.client = MongoClient(uri)
        return cls._instance

    def bulk_upsert(self, database_name, collection_name, documents, batch_size=1000):
        database = self.client[database_name]
        collection = database[collection_name]
        for start in range(0, len(documents), batch_size):
            batch = documents[start:start + batch_size]
            operations = [ReplaceOne({'_id': document['_id']}, document, upsert=True)
                for document in batch]
            collection.bulk_write(operations, ordered=False)
