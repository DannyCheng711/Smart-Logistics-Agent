#import required packages
import pandas as pd 
import numpy as np
import matplotlib.pyplot as plt
import descartes # for drawing a map
import geopandas as gpd
from shapely.geometry import Point, Polygon # for geometry shape


"""
input: dataframe (lat, longt)
output: dataframe (geometry)
"""

"""
# reference: https://towardsdatascience.com/geopandas-101-plot-any-data-with-a-latitude-and-longitude-on-a-map-98e01944b972
# pipwin: https://www.lfd.uci.edu/~gohlke/pythonlibs/#gdal
pip install pipwin
pipwin install shapely 
pipwin install gdal
pipwin install fiona
pip install geopandas
"""

df_data = pd.DataFrame(
    [['新北市汐止區大同路二段240號', 121.654052, 25.0654557],
     ['台北市中山區南京東路二段71號', 121.5307648, 25.0522473],
     ['台北市中正區和平西路一段20號', 121.5209167, 25.0266375], 
     ['新北市板橋區中山路一段118號', 121.4631081, 25.010392],
     ['基隆市孝二路86號一樓、二樓', 121.7406151, 25.1301458]], columns = ['Addr','Long','Lat'])

geom = [Point(pnt) for pnt in zip(df_data['Long'], df_data['Lat'])]
df_data_geo = gpd.GeoDataFrame(df_data, geometry = geom)
df_data_geo.to_file('./pickup_delivery_node.shp')  

