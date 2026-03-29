import psycopg2
import pandas as pd 
from sqlalchemy import create_engine

# Construct connection string
# postgresql://user:password@postgresserver/db
engine = create_engine('postgresql+psycopg2://postgres:6688@localhost/db_tms',
                        connect_args={'options': '-csearch_path={}'.format('public')})

def push_data(df, table, method):
    try: 
        with engine.connect() as conn:
            df.to_sql(table, con=conn, if_exists = method)
    
    except Exception as error:
        raise

def execute_sql(sql):
    try: 
        with engine.connect() as conn:
            conn.execute(sql)
    
    except Exception as error:
        raise

def fetch_order_data(instance_name):
    # connect DB
    try: 
        with engine.connect() as conn:
            df_sql = pd.read_sql(f"SELECT * FROM gis_order_data WHERE instance_name = '{instance_name}'", con = conn)   
        return df_sql

    except Exception as error:
        raise


def fetch_dist(st_pt:list, ed_pt:list):
    try:
        with engine.connect() as conn:
            df_sql = pd.read_sql(
                f"SELECT * FROM pgr_fromatob('gis_osm_car_roads', {st_pt[0]}, {st_pt[1]}, {ed_pt[0]}, {ed_pt[1]})"
                ,con = conn)
            print(df_sql) 
        return df_sql
    
    except Exception as error:
        raise