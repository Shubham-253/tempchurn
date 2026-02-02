import pandas as pd
try:
    df = pd.read_parquet('data/raw/washbook_usage.parquet')
    print("Columns:", df.columns.tolist())
    if 'usage_timestamp' in df.columns:
        print("usage_timestamp exists")
    else:
        print("usage_timestamp MISSING")
except Exception as e:
    print(e)
