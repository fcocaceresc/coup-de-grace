from coup_de_grace.simce.etl import canonicalize_names, extract, load, transform


def run(paths, uri, database_name):
    frame = extract(paths)
    frame = canonicalize_names(frame)
    records = [transform(row) for _, row in frame.iterrows()]
    load(uri, database_name, records)
