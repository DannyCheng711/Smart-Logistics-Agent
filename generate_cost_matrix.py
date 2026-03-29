#import required packages
import pandas as pd 
import numpy as np
from connection import push_data, execute_sql, fetch_dist, fetch_order_data

"""
# reference: https://towardsdatascience.com/geopandas-101-plot-any-data-with-a-latitude-and-longitude-on-a-map-98e01944b972
# pipwin: https://www.lfd.uci.edu/~gohlke/pythonlibs/#gdal
"""

class CostMatrix:
    """
    for sampling pickup and delvery nodes
    """
    def __init__(self):
        pass 
    
    def generate_geom_instance_data(self, filename, sheet):

        self.df_instance = pd.read_excel(filename, sheet_name = sheet, index_col= 0)

        self.df_instance['pk_geom'] = None
        self.df_instance['dl_geom'] = None
        self.df_instance['instance_name'] = sheet

        push_data(self.df_instance, "gis_order_data", "append")

        for node_type in ['pk', 'dl']:
            execute_sql(f"UPDATE gis_order_data SET {node_type}_geom = ST_SetSRID(ST_MakePoint({node_type}_lon, {node_type}_lat)::geometry , 4326)")
    

    def generate_cost_matrix(self, instance_name):
        df_order = fetch_order_data(instance_name)
        order_num = df_order.shape[0]
        node_num = order_num * 2
        cost_time_arr = np.zeros((node_num + 2, node_num + 2), dtype = float)
        cost_dist_arr = np.zeros((node_num + 2, node_num + 2), dtype = float)
        cost_result_list = []
        
        iter_num = 0

        print(node_num + 2)
        print('******************************')

        for i in range(node_num + 2):
            
            print(i)
            print('^^^^^^^^^^^^^')
            if (i == 0) | (i == node_num + 1) :
                # set depot location
                i_coo_arr = ['121.5729737', '25.0646555']
                i_addr = '台北市內湖區民權東路六段2號'
            elif i < order_num + 1:
                # get pickup nodes
                i_coo_arr = df_order.loc[i - 1, ['pk_lon','pk_lat']].values
                i_addr = df_order.loc[i - 1, 'pk_addr']
            else:
                # get delivery nodes 
                i_coo_arr = df_order.loc[i - 1 - order_num, ['dl_lon','dl_lat']].values
                i_addr = df_order.loc[i - 1 - order_num , 'dl_addr']

            for j in range(node_num + 2):

                print(j)
                print('###########')

                # set depot location
                if (j == 0) | (j == node_num + 1) :
                    j_coo_arr = ['121.5729737', '25.0646555']
                    j_addr = '台北市內湖區民權東路六段2號'
                # get pickup nodes
                elif j < order_num + 1:
                    j_coo_arr = df_order.loc[j - 1, ['pk_lon','pk_lat']].values
                    j_addr = df_order.loc[j - 1, 'pk_addr']
                # get delivery nodes
                else:
                    j_coo_arr = df_order.loc[j - 1 - order_num, ['dl_lon','dl_lat']].values
                    j_addr = df_order.loc[j - 1 - order_num, 'dl_addr']

                # if origin and destination nodes are the same, setting a large value
                if i == j :
                    cost_time_arr[i,j] = 1e6
                    cost_dist_arr[i,j] = 1e6
                    cost_result_list.append([i, i_addr, i_coo_arr[0], i_coo_arr[1], j, j_addr, j_coo_arr[0], j_coo_arr[1], 
                    1e6, None, None, 
                    1e6, None])

                # distance from depot to depot is 0
                elif ((i == 0) & (j == node_num + 1)):
                    cost_time_arr[i,j] = 0
                    cost_dist_arr[i,j] = 0
                    cost_result_list.append([i, i_addr, i_coo_arr[0], i_coo_arr[1], j, j_addr, j_coo_arr[0], j_coo_arr[1], 
                    0, None, None, 
                    0, None])

                else:
                    print(f"origin address: {i_coo_arr}")
                    print(f"destination address: {j_coo_arr}")

                    df_cost = fetch_dist(i_coo_arr, j_coo_arr)
                    print('===========================================')

                    cost_time_arr[i,j] = df_cost['routing_time_cost'].values[0]
                    cost_dist_arr[i,j] = df_cost['routing_dist_cost'].values[0]
                    cost_result_list.append([i, i_addr, i_coo_arr[0], i_coo_arr[1], j, j_addr, j_coo_arr[0], j_coo_arr[1], 
                        df_cost['routing_time_cost'].values[0] , df_cost['st_vid'].values[0], df_cost['ed_vid'].values[0], 
                        df_cost['routing_dist_cost'].values[0] ,  df_cost['routing_res'].values[0]])
        
        df_cost_detail = pd.DataFrame(cost_result_list, columns = ['o_node', 'o_addr', 'o_lon', 'o_lat' , 'd_node', 'd_addr', 'd_lon', 'd_lat',
            'time_routing_cost', 'time_route_st_vid', 'time_route_ed_vid', 'dist_routing_cost', 'time_route_res'])
        df_time_matrix = pd.DataFrame(cost_time_arr)
        df_dist_matrix = pd.DataFrame(cost_dist_arr)
        
        df_cost_detail.to_csv('./df_cost_detail.csv')
        df_time_matrix.to_csv('./time_matrix.csv')
        df_dist_matrix.to_csv('./dist_matrix.csv')
        
        df_cost_detail['filename'] = instance_name
        df_cost_detail = df_cost_detail.set_index('o_node')

        push_data(df_cost_detail, 'gis_cost_matrix','append')
    
        
            
            
if __name__ == "__main__":

    cost_matrix = CostMatrix()
    # for sheet_name in ['n5', 'n10', 'n15', 'n20', 'n25']:
    
    for sheet_name in ['n25']:
        
        cost_matrix.generate_geom_instance_data(filename = "./instance.xlsx", sheet = sheet_name)
        cost_matrix.generate_cost_matrix(sheet_name)

    
