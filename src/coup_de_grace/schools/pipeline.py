from coup_de_grace.schools.etl import extract, transform, load


def run(path, uri, database_name):
    frame = extract(path)
    documents = [transform(row) for _, row in frame.iterrows()]
    load(uri, database_name, documents)
