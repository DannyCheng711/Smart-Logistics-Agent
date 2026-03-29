import pandas as pd
import random
import re
import numpy as np
import matplotlib.pyplot as plt
import descartes # for drawing a map
import geopandas as gpd
import requests
import time
from shapely.geometry import Point, Polygon # for geometry shape



class ProblemInstance:
    """
    for sampling pickup and delvery nodes
    """
    def __init__(self, filename = "./order_data.xlsx"):
        """
        initial candicate pickup nodes, delivery nodes, products, time window length
        """ 
        self.df_pk_loc = pd.read_excel(filename, sheet_name = "訂單取貨點")
        self.df_dl_loc = pd.read_excel(filename, sheet_name = "顧客點")
        self.df_product = pd.read_excel(filename, sheet_name = "貨物")

        self.max_quantity = 5

        self.cand_time_window = {
            'morning': {
                'start': 9,
                'end': 12
            },
            'afternoon': {
                'start': 13,
                'end': 17
            }
        }
        
    def _random_delivery_house_number(self, location_range):
        """
        投遞範圍
        全 or 單全 set house number as 1
        雙全 set house number as 2
        """
        # all  number, cannot clarify the range, so just set it as 1
        if location_range == "全":
            return 1

        # all odd number, cannot clarify the range, so just set it as 1
        elif location_range == "單全":
            return 1
        
        # all even number, cannot clarify the range, so just set it as 2 
        elif location_range == "雙全":
            return 2

        # between two number 
        elif re.match(r'(\D)(\d+)號至(\d+)號', location_range):
            """
            單195號至315號
            """
            odd_tag = re.match(r'(\D)(\d+)號至(\d+)號', location_range).group(1)
            st_num = re.match(r'(\D)(\d+)號至(\d+)號', location_range).group(2)
            ed_num = re.match(r'(\D)(\d+)號至(\d+)號', location_range).group(3)

            if st_num == ed_num:
                return st_num

            elif odd_tag == "單":
                return random.randrange(int(st_num), int(ed_num), 1)
                
            elif odd_tag == "雙":
                return random.randrange(int(st_num), int(ed_num), 2)

            # exception
            else:
                return int(st_num)
        
        elif re.match(r'(\D)(\d+)(\D+)以(\D)', location_range):
            """
            雙210號以下
            """
            odd_tag = re.match(r'(\D)(\d+)(\D+)以(\D)', location_range).group(1)
            st_num = re.match(r'(\D)(\d+)(\D+)以(\D)', location_range).group(2)
            abv_tag = re.match(r'(\D)(\d+)(\D+)以(\D)', location_range).group(4)
            
            if abv_tag == "下":

                if odd_tag == "單":
                    return random.randrange(1, int(st_num), 2)

                elif odd_tag == "雙":
                    return random.randrange(2, int(st_num), 2)

                else:
                    return random.randrange(1, int(st_num), 1)

            else:
                # above or others, return a number
                return st_num 

        # start from a number 
        elif re.match(r'(\d+)(\w+)', location_range):
            return re.match(r'(\d+)(\w+)', location_range).group(1)
        
        # not start from a number 
        elif re.match(r'(\D+)(\d+)(\w+)', location_range):
            return re.match(r'(\D+)(\d+)(\w+)', location_range).group(2)

        else:
            return 1 
        
    def _get_address(self, node_type, id):
        """
        get the address from pickup location list or delivery location list
        type = 'pickup' or 'delivery'
        """
        if node_type == "pickup":
            address = self.df_pk_loc.loc[id]['住址']
        elif node_type == "delivery":
            del_row= self.df_dl_loc.loc[id]
            address = del_row['縣市名稱'] + del_row['鄉鎮市區'] + del_row['原始路名'] + \
                str(self._random_delivery_house_number(del_row['投遞範圍'])) + '號'
        return address

    def _get_lon_lat(self, address):

        self.url = "https://www.google.com.tw/maps/place"
        self.sleep_time = 10

        address_new = re.search("\S+號", address)
        if address_new:
            address_new = address_new.group()
        else:
            raise Exception("Address is incorrect foramt!")
        
        try:
            find_lon_lat = False
            find_iter = 3
            while ((not find_lon_lat) and (find_iter >= 0)):
                # send request to google map url
                response = requests.get("{}/{}".format(self.url, address_new))

                # find longitude and latitude in the text
                tmp_r = re.findall("\d+\.\d+,\d+\.\d+", response.text)

                # check the result in taiwan
                for axis in tmp_r:
                    y, x = axis.split(",")
                    y = float(y)
                    x = float(x)
                    if (22 <= y <= 26) and (120 <= x <= 123):
                        find_lon_lat = True
                    if find_lon_lat:
                        return x, y
                
                if not find_lon_lat:
                    find_iter = find_iter - 1
                    print(f"{address} : Can't find suitable x, y")
                    time.sleep(3)

            return None, None

        except Exception as e:
            print("Error: {}, Address: {}".format(e, address))
            return None, None

    def generate_instance(self, instance_size, period="morning"):

        """
        generate each requirement
        including:
            'pickup_location_id', 'pk_addr', 'pk_lon', 'pk_lat', 'pk_tw', 
            'order_detail', 
            'delivery_location_id', 'dl_addr', 'dl_lon', 'dl_lat', 'dl_tw'
        """

        instance_list = []
        for n in range(instance_size):
            num_of_product = random.randrange(1, self.max_quantity)
            prod_list = []
            # generate products 
            for _ in range(num_of_product):
                prod_id = random.randrange(0, self.df_product.shape[0])
                row = self.df_product.loc[prod_id]
                prod_dict = {
                    "product_type": row['貨物名稱'],
                    "product_name": row['規格'],
                    "product_cm3": row['寬'] * row['深'] * row['高'] / 1000 # cm
                }
                prod_list.append(prod_dict)
            
            # generate pickup node
            pk_lon = None
            pk_lat = None 
            while ((pk_lon is None) and (pk_lat is None)):
                pk_loc_id = random.randrange(0, self.df_pk_loc.shape[0])
                pk_addr = self._get_address(node_type="pickup", id = pk_loc_id)
                pk_lon, pk_lat = self._get_lon_lat(pk_addr)
            pk_tw = random.sample(
                range(self.cand_time_window['morning']['start'], self.cand_time_window['morning']['end']), 2)
            pk_tw = sorted(pk_tw)
            
            # generate delivery node 
            dl_lon = None
            dl_lat = None 
            while ((dl_lon is None) and (dl_lat is None)):
                dl_loc_id = random.randrange(0, self.df_dl_loc.shape[0])
                dl_addr = self._get_address(node_type = "delivery", id = dl_loc_id)
                dl_lon, dl_lat = self._get_lon_lat(dl_addr)

            dl_tw = random.sample(
                range(self.cand_time_window['afternoon']['start'], self.cand_time_window['afternoon']['end']), 2)
            dl_tw = sorted(dl_tw)

            instance_list.append(
                [pk_loc_id, pk_addr, pk_lon, pk_lat, pk_tw, prod_list, 
                 dl_loc_id, dl_addr, dl_lon, dl_lat, dl_tw]
            )
        
        df_instance = pd.DataFrame( instance_list, 
            columns=['pickup_location_id', 'pk_addr', 'pk_lon', 'pk_lat', 'pk_tw', 'order_detail', 
                    'delivery_location_id',  'dl_addr', 'dl_lon', 'dl_lat', 'dl_tw'])

        print(df_instance.head())
        df_instance.reset_index(inplace=True, drop=True)

        return df_instance

        
if __name__ == "__main__":

    prob_instance = ProblemInstance()
    # 5, 10, 15, 20, 25

    with pd.ExcelWriter('instance.xlsx') as writer:  

        df_instance_5 = prob_instance.generate_instance(5)
        df_instance_5.to_excel(writer, sheet_name='n5')
        df_instance_15 = prob_instance.generate_instance(10)
        df_instance_15.to_excel(writer, sheet_name='n10')
        df_instance_20 = prob_instance.generate_instance(15)
        df_instance_20.to_excel(writer, sheet_name='n15')
        df_instance_25 = prob_instance.generate_instance(20)
        df_instance_25.to_excel(writer, sheet_name='n20')
        df_instance_50 = prob_instance.generate_instance(25)
        df_instance_50.to_excel(writer, sheet_name='n25')

        
    