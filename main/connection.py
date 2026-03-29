from sqlalchemy import create_engine
import psycopg2
import pandas as pd
import numpy as np
import datetime
from config import db_config


# Database connection
def create_engine_config():
    user = db_config.user
    pwd = db_config.pwd
    ip = db_config.ip
    db = db_config.db
    engine_config = f"postgresql+psycopg2://{user}:{pwd}@{ip}/{db}"
    return engine_config

def fetch_order_data():
    # connect DB
    engine_config = create_engine_config()
    con = create_engine(engine_config)
    try: 
        with con.begin() as conn:
            df_sql = pd.read_sql(f"SELECT * FROM gis_order_data", con = conn)   
        return df_sql

    except Exception as error:
        raise

def push_data_db(df, table_name, method):
    engine_config = create_engine_config()
    con = create_engine(engine_config)
    try:
        with con.begin() as conn:
            df.to_sql(table_name, if_exists=method, con=conn, index = False)

    except Exception as error:
        raise

def fetch_dist(st_pt:list, ed_pt:list):
    engine_config = create_engine_config()
    con = create_engine(engine_config)
    try:
        with con.begin() as conn:
            df_sql = pd.read_sql(
                f"SELECT * FROM pgr_fromatob('gis_osm_north_tw_car_roads', {st_pt[0]}, {st_pt[1]}, {ed_pt[0]}, {ed_pt[1]})"
                ,con = conn)
            print(df_sql) 
        return df_sql
    
    except Exception as error:
        raise

def fetch_cost_matrix():
    engine_config = create_engine_config()
    con = create_engine(engine_config)
    try: 
        with con.begin() as conn:
            df_sql = pd.read_sql(f"SELECT o_node, d_node, time_routing_cost, dist_routing_cost FROM gis_cost_matrix", con = conn)   
        return df_sql

    except Exception as error:
        raise

if __name__ == "__main__":
    fetch_order_data()
    fetch_dist([121.5139133, 25.007822], [121.746197, 25.132112], 'time')



    