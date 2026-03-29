from __future__ import division
from dataclasses import replace
import pandas as pd
import numpy as np
from soupsieve import select
from connection import push_data_db, fetch_order_data, fetch_cost_matrix
from ast import literal_eval
import time 
import copy as cp
import random
import math

class ALNSService():
    def __init__(self):
        self.st_time = 13
        self.K = 10 # 5
        self.K_os = 5 
        self.q = 31 * 18 * 11
        # self.df_order = fetch_order_data()
        self.df_order = pd.read_csv('./n20_v2.csv')

        # self.df_order = self.df_order[:3]

        self.k_list = [i for i in range(self.K)]
        self.k_os_list = [i for i in range(self.K, self.K + self.K_os)]

        self.k_os_list = [] # tmp

        self.P = self.df_order.shape[0]
        self.N = 2 * self.P
        self.n_list = [i + 1 for i in range(self.N)]
        self.orig = 0
        self.dest = self.N + 1
        self.all_n_list = self.n_list.copy()
        self.all_n_list.insert(0,self.orig)
        self.all_n_list.append(self.dest)
        self.big_M = 1e4
        self.ro = 0.8 # 0.4
        self.score_1 = 33
        self.score_2 = 9
        self.score_3 = 13 
        # self.df_cost_mtrx =  fetch_cost_matrix()
        self.df_cost_mtrx = pd.read_csv('./gis_cost_matrix.csv')

        # round
        self.df_cost_mtrx['time_routing_cost'] = round(self.df_cost_mtrx['time_routing_cost'], 2)
        self.df_cost_mtrx['dist_routing_cost'] = round(self.df_cost_mtrx['dist_routing_cost'], 2)

        self.graph = {}
        for i in self.all_n_list:
            adj_node_dict = {}
            for j in self.all_n_list:
                time_cost = self.df_cost_mtrx[
                    (self.df_cost_mtrx['o_node'] == i) & (self.df_cost_mtrx['d_node'] == j)]['time_routing_cost'].values[0]
                dist_cost = self.df_cost_mtrx[
                    (self.df_cost_mtrx['o_node'] == i) & (self.df_cost_mtrx['d_node'] == j)]['dist_routing_cost'].values[0]

                # tmp
                if ((i == self.orig) & (j == self.dest)):
                    time_cost = 0
                    dist_cost = 0

                if ((time_cost != 1e8) & (dist_cost != 1e8)):    
                    adj_node_dict[j] = [time_cost, dist_cost]
             
            self.graph[i] = adj_node_dict
                
        self.pic_node = {}
        self.del_node = {}
        self.ord_dict = {}
        self.df_order['order_detail'] = self.df_order['order_detail'].apply(lambda x: literal_eval(x))
        # need + 1 because 0 is the origin node
        for i in range(self.P):
            cbm = 0
            for prd_dict in self.df_order.loc[i, 'order_detail']:
                cbm = cbm + prd_dict['product_CBM']
            self.del_node[i + 1 + self.P] = {
                'demand': round(-cbm, 2), # cbm to cm3
                'tw':[(self.df_order.loc[i, 'dl_tw'] - self.st_time) * 60,
                         (self.df_order.loc[i, 'dl_tw'] + 2 - self.st_time) * 60],
                'rev_rate': self.df_order.loc[i, 'dl_rate']}
            self.pic_node[i + 1] = {
                'demand': round(cbm, 2),
                'tw':[(self.df_order.loc[i, 'pk_tw'] - self.st_time) * 60,
                         (self.df_order.loc[i, 'pk_tw'] + 2 - self.st_time) * 60]}
            
            self.ord_dict[i] = [i + 1, i + 1 + self.P]
                
        print(self.pic_node)
        print(self.del_node)
        print(self.ord_dict)

        self.init_node_dict = {}
        for node in self.all_n_list:
            if ((node == self.orig) or (node == self.dest)):
                 self.init_node_dict[node] = {
                    'node_t': 0,
                    'node_wait':0,
                    'node_cap':0,
                    'node_m_shift': 1e6,
                    'pre_node':None,
                    'suc_node':None
                }
            else:
                 self.init_node_dict[node] = {
                    'node_t': 0,
                    'node_wait': 0,
                    'node_cap': 0, 
                    'node_m_shift': 1e6,
                    'pre_node': None,
                    'suc_node':None
                }
        
        self.init_route_dict = {}
        for k in self.k_list + self.k_os_list:
            self.init_route_dict[k]= [self.orig, self.dest]

    def _node_feasible(self, route, pos, k, node_idx, node, node_dict):
        feasible_flag = False
        inc_cost = 0
        if node in self.pic_node.keys():
            pd_node_dict = self.pic_node
        else:
            pd_node_dict = self.del_node

        # check capacity
        cap_node = node_dict[pos]['node_cap'] + pd_node_dict[node]['demand']

        # capacity feasible
        if (cap_node >= 0) & (cap_node <= self.q):
            # check arrive time = t_i_k + c_i_j 
            t_node = node_dict[pos]['node_t'] + self.graph[pos][node][0]

            # feasible arrive time
            if t_node <= pd_node_dict[node]['tw'][1]:
                # feasible arrive time and no wait time
                if t_node >= pd_node_dict[node]['tw'][0]:
                    wait_node = 0
                # feasible arrive time but wait time
                else: 
                    wait_node = pd_node_dict[node]['tw'][0] - t_node
                pos_next = route[node_idx + 1]
                shift_node = self.graph[pos][node][0] + self.graph[node][pos_next][0] + wait_node - self.graph[pos][pos_next][0]
                inc_cost = self.graph[pos][node][1] + self.graph[node][pos_next][1] - self.graph[pos][pos_next][1]
                # check m_shift 
                # m_shift = wait at node + time window buffer
                if shift_node <= node_dict[pos_next]['node_m_shift']:
                    # feasible 
                    feasible_flag = True

        return feasible_flag, inc_cost

    def _update_route_node(self, route, node_dict):

        for node_idx, node in enumerate(route):

            if (node != self.orig) & (node != self.dest):
                if node in self.pic_node.keys():
                    pd_node_dict = self.pic_node
                else:
                    pd_node_dict = self.del_node
                
                # update capacity
                node_dict[node]['node_cap'] = node_dict[route[node_idx - 1]]['node_cap'] + pd_node_dict[node]['demand']
                # update arrive time = t_i_k + c_i_j 
                t_node = node_dict[route[node_idx - 1]]['node_t'] + self.graph[route[node_idx - 1]][node][0]
                # no wait time
                if t_node >= pd_node_dict[node]['tw'][0]:
                    node_dict[node]['node_wait'] = 0
                    node_dict[node]['node_t'] = t_node
                # with wait time
                else: 
                    node_dict[node]['node_wait'] = pd_node_dict[node]['tw'][0] - t_node
                    node_dict[node]['node_t'] = pd_node_dict[node]['tw'][0]

                node_dict[node]['pre_node'] = route[node_idx - 1]
                node_dict[node]['suc_node'] = route[node_idx + 1]

        # update m_shift
        for node_idx, node in enumerate(route):

            m_node_idx = len(route) - node_idx - 1
            m_node = route[m_node_idx]
            
            if (m_node != self.orig) & (m_node != self.dest):
                if m_node in self.pic_node.keys():
                    pd_node_dict = self.pic_node
                else:
                    pd_node_dict = self.del_node
                # for calculate m_shift, we should start from last node
                m_node_next = route[m_node_idx + 1]
                node_dict[m_node]['node_m_shift'] = min(
                    node_dict[m_node]['node_wait'] + (pd_node_dict[m_node]['tw'][1] - node_dict[m_node]['node_t']), 
                    node_dict[m_node_next]['node_m_shift'])


        return node_dict
                                        
    def _greedy_insert_oper(self, rem_route, order, node_dict):
        feasible_insert =  True
        better_insert = True
        route_insert = rem_route.copy()
        init_node_dict = cp.deepcopy(node_dict)

        # sort order by the avg. value of pickup node start time window and delivery node end time window
        ord_list = []
        avg_tw_list = []
        for ord_idx, node_list in order.items():
            ord_list.append(ord_idx)
            avg_tw_list.append(
                (self.pic_node[node_list[0]]['tw'][0] + self.del_node[node_list[1]]['tw'][0]) / 2)
        
        sorted_ord_tw_zip_list = sorted(zip(ord_list, avg_tw_list), key=lambda x: x[1])
        sorted_ord_tw_list = list(zip(*sorted_ord_tw_zip_list))[0]
        
        for ord_idx in sorted_ord_tw_list:
            node_list = order[ord_idx]
            p_node = node_list[0]
            d_node = node_list[1]
            cand_pos_list = []

            for k, route in rem_route.items():
                # check feasible position for p node
                for node_idx_p, pos_p in enumerate(route):
                    tmp_route_p = route.copy()
                    tmp_node_dict_p = cp.deepcopy(node_dict)

                    if pos_p != self.dest:
                        feasible_p, inc_cost_p = self._node_feasible(tmp_route_p, pos_p, k, node_idx_p, p_node, tmp_node_dict_p)
                        
                        # if feasible, update tmp route
                        if feasible_p:
                            tmp_route_p.insert(node_idx_p + 1, p_node)
                            tmp_node_dict_p = self._update_route_node(tmp_route_p, tmp_node_dict_p)

                            # check feasible position for d node
                            for node_idx_d, pos_d in enumerate(tmp_route_p):
                                tmp_route_d = tmp_route_p.copy()
                                tmp_node_dict_d = cp.deepcopy(tmp_node_dict_p)

                                # d node should be inserted after p node
                                if (pos_d != self.dest) & (node_idx_d >= node_idx_p + 1):

                                    feasible_d, inc_cost_d = self._node_feasible(tmp_route_d, pos_d, k, node_idx_d, d_node, tmp_node_dict_d)

                                    # if feasible, update tmp route
                                    if feasible_d:

                                        tmp_route_d.insert(node_idx_d + 1, d_node)
                                        tmp_node_dict_d = self._update_route_node(tmp_route_d, tmp_node_dict_d)

                                        # if pickup and delivery nodes are both feasible 
                                        # cand_list : [route_idx, pre_pickup, pre_delivery, inc_cost, feasible_node_dict_by_k]

                                        if len(cand_pos_list) == 0:
                                            cand_pos_list.append([k, pos_p, pos_d, inc_cost_p + inc_cost_d, tmp_node_dict_d])
                                        else:
                                            for cand_pos_idx, cand_pos in enumerate(cand_pos_list):
                                                if inc_cost_p + inc_cost_d <= cand_pos[3]:
                                                    cand_pos_list.insert(cand_pos_idx, [k, pos_p, pos_d, inc_cost_p + inc_cost_d, tmp_node_dict_d])
                                                    break
                                                else:
                                                    cand_pos_list.append([k, pos_p, pos_d, inc_cost_p + inc_cost_d, tmp_node_dict_d])
                                                    break

            # select pos with min inc_cost
            # update route and record ord_idx is inserted
            if len(cand_pos_list) > 0:
                select_cand_pos = cand_pos_list[0]
                select_route = select_cand_pos[0]
                for node_idx, pos in enumerate(route_insert[select_route]):
                    # p_node position 
                    if pos == select_cand_pos[1]:
                        route_insert[select_route].insert(node_idx + 1, p_node)
                    # d_node position  
                    if pos == select_cand_pos[2]:
                        route_insert[select_route].insert(node_idx + 1, d_node)

                select_node_dict = select_cand_pos[4]

                # update node info 
                for node, node_info in select_node_dict.items():
                    node_dict[node] = node_info

            else:
                feasible_insert = False
                node_dict = cp.deepcopy(init_node_dict)
                break
        
        return node_dict, route_insert, feasible_insert

    def _regret_insert_oper(self, rem_route, order, node_dict):
        feasible_insert =  True
        better_insert = True
        route_insert = rem_route.copy()
        
        cand_order = order.copy()
        init_node_dict = cp.deepcopy(node_dict)

        while len(cand_order) > 0:
            regret_cand_pos_list = []
            for ord_idx, node_list in cand_order.items():
                p_node = node_list[0]
                d_node = node_list[1]
                # for each order, calculate regret value
                cand_pos_list = []
                
                for k, route in rem_route.items():
                    # check feasible position for p node
                    for node_idx_p, pos_p in enumerate(route):
                        tmp_route_p = route.copy()
                        tmp_node_dict_p = cp.deepcopy(node_dict)

                        if pos_p != self.dest:

                            feasible_p, inc_cost_p = self._node_feasible(tmp_route_p, pos_p, k, node_idx_p, p_node, tmp_node_dict_p)
                            
                            # if feasible, update tmp route
                            if feasible_p:
                                tmp_route_p.insert(node_idx_p + 1, p_node)
                                tmp_node_dict_p = self._update_route_node(tmp_route_p, tmp_node_dict_p)

                                # check feasible position for d node
                                for node_idx_d, pos_d in enumerate(tmp_route_p):
                                    tmp_route_d = tmp_route_p.copy()
                                    tmp_node_dict_d = cp.deepcopy(tmp_node_dict_p)

                                    # d node should be inserted after p node
                                    if (pos_d != self.dest) & (node_idx_d >= node_idx_p + 1):

                                        feasible_d, inc_cost_d = self._node_feasible(tmp_route_d, pos_d, k, node_idx_d, d_node, tmp_node_dict_d)

                                        # if feasible, update tmp route
                                        if feasible_d:

                                            tmp_route_d.insert(node_idx_d + 1, d_node)
                                            tmp_node_dict_d = self._update_route_node(tmp_route_d, tmp_node_dict_d)

                                            # if pickup and delivery nodes are both feasible 
                                            # cand_list : [route_idx, pre_pickup, pre_delivery, inc_cost, feasible_node_dict_by_k]
                                            if len(cand_pos_list) == 0:
                                                cand_pos_list.append([k, pos_p, pos_d, inc_cost_p + inc_cost_d, tmp_node_dict_d])
                                            else:
                                                for cand_pos_idx, cand_pos in enumerate(cand_pos_list):
                                                    if inc_cost_p + inc_cost_d <= cand_pos[3]:
                                                        cand_pos_list.insert(cand_pos_idx, [k, pos_p, pos_d, inc_cost_p + inc_cost_d, tmp_node_dict_d])
                                                        break
                                                    else:
                                                        cand_pos_list.append([k, pos_p, pos_d, inc_cost_p + inc_cost_d, tmp_node_dict_d])
                                                        break
                
                # regret_cand_pos : [order_idx, route_idx, pre_pickup, pre_delivery, regret_cost, feasible_node_dict_by_k]
                if len(cand_pos_list) >= 2:
                    regret_cand_pos = cand_pos_list[0].copy()
                    regret_cand_pos[3] = cand_pos_list[1][3] - cand_pos_list[0][3]
                    regret_cand_pos.insert(0, ord_idx)

                elif len(cand_pos_list) == 1:
                    regret_cand_pos = cand_pos_list[0].copy()
                    regret_cand_pos[3] = cand_pos_list[1][3] - self.big_M
                    regret_cand_pos.insert(0, ord_idx)  
                # sort regret cand pos 
                if len(regret_cand_pos_list) == 0:
                    regret_cand_pos_list.append(regret_cand_pos)
                else:
                    for reg_cand_pos_idx, reg_cand_pos in enumerate(regret_cand_pos_list):
                        if regret_cand_pos[3] <= reg_cand_pos[3]:
                            regret_cand_pos_list.insert(reg_cand_pos_idx, regret_cand_pos)
                            break
                        else:
                            regret_cand_pos_list.append(regret_cand_pos)
                            break

            # select pos with max inc_cost
            # update route and record ord_idx is inserted
            # remove select_order
            if len(regret_cand_pos_list) > 0:
                select_cand_pos = regret_cand_pos_list[-1]
                select_ord = select_cand_pos[0]
                select_p_node = cand_order[select_ord][0]
                select_d_node = cand_order[select_ord][1]
                cand_order.pop(select_ord)

                select_route = select_cand_pos[1]
                for node_idx, pos in enumerate(route_insert[select_route]):
                    # p_node position 
                    if pos == select_cand_pos[2]:
                        route_insert[select_route].insert(node_idx + 1, select_p_node)
                    # d_node position  
                    if pos == select_cand_pos[3]:
                        route_insert[select_route].insert(node_idx + 1, select_d_node)

                select_node_dict = select_cand_pos[5]

                # update node info 
                for node, node_info in select_node_dict.items():
                    node_dict[node] = node_info

            else:
                feasible_insert = False
                node_dict = cp.deepcopy(init_node_dict)
                break
            
        return node_dict, route_insert, feasible_insert

    def _remove_random_oper(self, node_dict, route_dict):
        # remove parameter
        num_q = random.choice(range(1, math.ceil(self.ro * self.P)))
        # sampling without replacement
        remove_ord_list = random.sample(list(self.ord_dict.keys()), k=num_q)
        # remove order from route
        for order in remove_ord_list:
            node_list = self.ord_dict[order]
            for node in node_list:
                node_dict.pop(node)
                for route_list in route_dict.values():
                    if node in route_list:
                        route_list.remove(node)

        # update node info
        for route in route_dict.values():
            node_dict = self._update_route_node(route, node_dict)

        return node_dict, route_dict    

    def _remove_shaw_oper(self, node_dict, route_dict):
        # remove parameter
        num_q = random.choice(range(1, math.ceil(self.ro * self.P)))
        # sampling without replacement, sampling one item
        # remove from feasible solution, so all the order will be in the route
        select_req_list = random.sample(list(self.ord_dict.keys()), k = 1)

        # given weight
        d_weight = 9
        t_weight = 3
        c_weight = 2

        remove_ord_list = select_req_list.copy()
        while len(remove_ord_list) < num_q:
            # random select candidate removed order and calculate shaw value 
            select_req = random.sample(remove_ord_list, k = 1)[0]
            # find difference set, not in removed order yet 
            cand_set_list = list(set(self.ord_dict.keys()) - set(remove_ord_list))
            # calculate R(i,j)
            r_list = []
            for cand_req in cand_set_list:
                
                select_req_pk = self.ord_dict[select_req][0]
                select_req_dl = self.ord_dict[select_req][1]
                cand_req_pk = self.ord_dict[cand_req][0]
                cand_req_dl = self.ord_dict[cand_req][1]

                r_list.append(
                    # distance diff
                    d_weight * (self.graph[select_req_pk][cand_req_pk][1] + self.graph[select_req_dl][cand_req_dl][1]) 
                    # arrival time diff
                    + t_weight * (abs(node_dict[select_req_pk]['node_t'] - node_dict[cand_req_pk]['node_t']) 
                        + abs(node_dict[select_req_dl]['node_t'] - node_dict[cand_req_dl]['node_t']))
                    # capacity diff
                    + c_weight * abs(self.pic_node[select_req_pk]['demand'] - self.pic_node[cand_req_pk]['demand']))
            
            # sort r value
            sort_r_list = sorted(zip(cand_set_list, r_list), key=lambda x: x[1])
            # randomly generate a value between 0 and 1 
            # p power parameter = 6
            random_para = random.random()
            pow_para = 6
            select_idx = round(random_para**pow_para*len(cand_set_list))
            if select_idx == len(cand_set_list):
                select_idx = select_idx - 1

            remove_ord_list.append(sort_r_list[select_idx][0])
        
        # remove order from route
        for order in remove_ord_list:
            node_list = self.ord_dict[order]
            for node in node_list:
                node_dict.pop(node)
                for route_list in route_dict.values():
                    if node in route_list:
                        route_list.remove(node)

        # update node info
        for route in route_dict.values():
            node_dict = self._update_route_node(route, node_dict)

        return node_dict, route_dict    
    
    def _remove_worst_oper(self, node_dict, route_dict):
        # remove parameter
        num_q = random.choice(range(1, math.ceil(self.ro * self.P)))
        while num_q > 0:
            cost_list = []
            select_order_list = []
            # calculate cost increased cost
            for order in list(self.ord_dict.keys()):
                req_pk = self.ord_dict[order][0]
                req_dl = self.ord_dict[order][1]
                for route_idx, route_list in route_dict.items():
                    # order request in specific route 
                    if req_pk in route_list:
                        route_list_tmp = route_list.copy()
                        # tmp remove select order
                        route_list_tmp.remove(req_pk)
                        route_list_tmp.remove(req_dl)
                        route_cost_bf = 0
                        for node_idx, node in enumerate(route_list):
                            if node != self.dest:
                                route_cost_bf += self.graph[node][route_list[node_idx + 1]][1]
                        route_cost_af = 0
                        for node_idx, node in enumerate(route_list_tmp):
                            if node != self.dest:
                                route_cost_af += self.graph[node][route_list_tmp[node_idx + 1]][1]
                        
                        cost_af_remv = route_cost_bf - route_cost_af
                        if len(cost_list) == 0:
                            cost_list.append(cost_af_remv)
                            select_order_list.append(order)
                        else:
                            for cost_idx, cost in enumerate(cost_list):
                                if cost_af_remv < cost:
                                    cost_list.insert(cost_idx, cost_af_remv)
                                    select_order_list.insert(cost_idx, order)
                                    break
                                else:
                                    cost_list.append(cost_af_remv)
                                    select_order_list.append(order)
                                    break
                        
                        # order is found 
                        break
            
            # remove order with max removed cost
            order = select_order_list[-1]
            node_list = self.ord_dict[order]
            for node in node_list:
                node_dict.pop(node)
                for route_list in route_dict.values():
                    if node in route_list:
                        route_list.remove(node)

            # update node info
            for route in route_dict.values():
                node_dict = self._update_route_node(route, node_dict)

            num_q = num_q - 1
                   
        return node_dict, route_dict 
                        
      
    def task(self):
        # set node attr
        # k, t, wait, cap, pre_node, suc_node
        # set cur max shift and cur route
        cur_node_dict = cp.deepcopy(self.init_node_dict)
        cur_route_dict = cp.deepcopy(self.init_route_dict)
        cur_route_cost = 0

        # adj_rate = 0.1 
        iter_num = 50

        cur_node_dict, cur_route_dict, feasible = self._greedy_insert_oper(cur_route_dict, self.ord_dict, cur_node_dict)
        
        if feasible: 

            rmv_weight_list = [1,1,1]
            ins_weight_list = [1,1]
            rmv_oper_list = ['random','shaw','worst']
            ins_oper_list = ['greedy', 'regret']

            # calculate current route cost
            for route_idx, route_list in cur_route_dict.items():
                for node_idx, node in enumerate(route_list):
                    if node != self.dest:
                        cur_route_cost += self.graph[node][route_list[node_idx + 1]][1]
            
            best_node_dict = cp.deepcopy(cur_node_dict)
            best_route_dict = cp.deepcopy(cur_route_dict)
            best_route_cost = cur_route_cost

            print("init_cost:")
            print(cur_route_cost)
            print('------')
            print(cur_route_dict)
            print('=============================')

            while iter_num > 0:
                print("iter: " + str(iter_num))
                iter_num = iter_num - 1
                select_rmv_oper = random.choices(rmv_oper_list, weights = rmv_weight_list, k=1)[0]
                if select_rmv_oper == 'random':
                    print("apply remove operation random")
                    cur_rem_node_dict , cur_rem_route_dict = self._remove_random_oper(cur_node_dict,cur_route_dict)
                elif select_rmv_oper == 'shaw':
                    print("apply remove operation shaw")
                    cur_rem_node_dict , cur_rem_route_dict = self._remove_shaw_oper(cur_node_dict,cur_route_dict)
                else:
                    print("apply remove operation worst")
                    cur_rem_node_dict , cur_rem_route_dict  = self._remove_worst_oper(cur_node_dict,cur_route_dict)

                # update remove order dict
                rem_ord_dict = self.ord_dict.copy()
                for ord_idx, ord_value in self.ord_dict.items():
                    check = True
                    for ord_node in ord_value:
                        if ord_node not in cur_rem_node_dict.keys():
                            check = False 
                        else:
                            check = True
                    if check :
                        rem_ord_dict.pop(ord_idx)

                # update node dict with init node not in the node dict
                for node in self.n_list:
                    if node not in cur_rem_node_dict.keys():
                        cur_rem_node_dict[node] = {
                            'node_t': 0,
                            'node_wait': 0,
                            'node_cap': 0, 
                            'node_m_shift': 1e6,
                            'pre_node': None,
                            'suc_node':None
                        }

                select_ins_oper = random.choices(ins_oper_list, weights= ins_weight_list, k=1)[0]
                if select_ins_oper == 'greedy':
                    print("apply insert operation greedy")
                    tmp_node_dict, tmp_route_dict, feasible = self._greedy_insert_oper(cur_rem_route_dict, rem_ord_dict, cur_rem_node_dict)
                else:
                    print("apply insert operation regret")
                    tmp_node_dict, tmp_route_dict, feasible = self._regret_insert_oper(cur_rem_route_dict, rem_ord_dict, cur_rem_node_dict)
 
                if feasible:
                    # calculate tmp current route cost
                    tmp_route_cost = 0 
                    for route_idx, route_list in tmp_route_dict.items():
                        for node_idx, node in enumerate(route_list):
                            if node != self.dest:
                                tmp_route_cost += self.graph[node][route_list[node_idx + 1]][1]
                    
                    # scenario 1: tmp_route_cost is better than cur_route_cost and best_route_cost, updated
                    print('tmp cost: ' + str(tmp_route_cost))
                    if tmp_route_cost < best_route_cost:
                        cur_node_dict = cp.deepcopy(tmp_node_dict)
                        cur_route_dict = cp.deepcopy(tmp_route_dict)
                        best_node_dict = cp.deepcopy(cur_node_dict)
                        best_route_dict = cp.deepcopy(cur_route_dict)
                        best_route_cost = tmp_route_cost
                        rmv_idx = rmv_oper_list.index(select_rmv_oper)
                        ins_idx = ins_oper_list.index(select_ins_oper)
                        rmv_weight_list[rmv_idx] = rmv_weight_list[rmv_idx] + self.score_1 
                        ins_weight_list[ins_idx] = ins_weight_list[ins_idx] + self.score_1

                        print("best solution update")
                    
                    elif tmp_route_cost < cur_route_cost:
                        cur_node_dict = cp.deepcopy(tmp_node_dict)
                        cur_route_dict = cp.deepcopy(tmp_route_dict)
                        cur_route_cost = tmp_route_cost
                        rmv_idx = rmv_oper_list.index(select_rmv_oper)
                        ins_idx = ins_oper_list.index(select_ins_oper)
                        rmv_weight_list[rmv_idx] = rmv_weight_list[rmv_idx] + self.score_2
                        ins_weight_list[ins_idx] = ins_weight_list[ins_idx] + self.score_2

                        print("current solution update")

        else:
            print("cannot find feasible initial solution")

        print('***************************')
        print('cost')
        print(best_route_cost)
        print('------')
        print(best_route_dict)
        print(feasible)
        print('***************************')
        
        
if __name__ == "__main__":
    alns = ALNSService()
    alns.task()
    
    