import pandas as pd
try:
    df = pd.read_parquet('data/raw/washbook_usage.parquet', columns=['region'])
    print("Unique Regions:", df['region'].unique())
except Exception as e:
    print(e)
