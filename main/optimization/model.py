from __future__ import division
import pandas as pd
import numpy as np
# from connection import push_data_db, fetch_order_data, fetch_cost_matrix
from ast import literal_eval
from  ortools.linear_solver import pywraplp
import time 

class ORToolModelService():
    def __init__(self):
        self.st_time = 13
        self.K = 5
        self.K_os = 5 
        self.q = 310 * 180 * 110 # cm 
        # self.df_order = fetch_order_data()
        self.df_order = pd.read_csv('./n20_v2.csv')
        print(self.df_order[:5])

        self.df_order = self.df_order[:20]

        self.k_list = [i for i in range(self.K)]
        self.k_os_list = [i for i in range(self.K, self.K + self.K_os)]
        print(self.k_list)
        print(self.k_os_list)
        self.P = self.df_order.shape[0]
        self.N = 2 * self.P
        self.n_list = [i + 1 for i in range(self.N)]
        self.orig = 0
        self.dest = self.N + 1
        self.all_n_list = self.n_list.copy()
        self.all_n_list.insert(0,self.orig)
        self.all_n_list.append(self.dest)
        self.big_M = 1e4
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
                
        print(self.pic_node)
        print(self.del_node)

    def _create_model(self):
        
        self.model = pywraplp.Solver_CreateSolver('SAT_INTEGER_PROGRAMMING')
        self.x = {}
        self.t = {}
        self.s = {}
        
    def _set_variable(self):
        for i, value in self.graph.items():
            for j in value.keys():
                for k in (self.k_list + self.k_os_list):
                    name_x = 'x_' + str(i) + '_' + str(j) + '_' + str(k)

                    self.x[i,j,k] = self.model.BoolVar(name_x)
                
        for i in self.all_n_list:
            for k in (self.k_list + self.k_os_list):
                name_t = 't_' + str(i) + '_' + str(k)
                name_s = 's_' + str(i) + '_' + str(k)
                
                if i == 0:
                    self.t[i,k] = self.model.IntVar(0, 0, name_t)
                    self.s[i,k] = self.model.IntVar(0, self.q * 1e2 , name_s)
                else:
                    self.t[i,k] = self.model.IntVar(0, 600 * 1e2, name_t)
                    self.s[i,k] = self.model.IntVar(0, self.q * 1e2 , name_s)
        
        self.g = self.model.IntVar(0, self.big_M, 'g')
        self.h = self.model.IntVar(0, self.big_M, 'h')

    def _set_constraint(self):
        # constraint 1 to 3 : flow balance constraint 
        for k in (self.k_list + self.k_os_list):
            sum_x_o_expr = 0
            for j in (self.n_list + [self.dest]):
                # if arc(0,j) existed
                if j in self.graph[0].keys(): 
                    sum_x_o_expr += self.x[0,j,k]
            
            self.model.Add(sum_x_o_expr == 1)
        
        for k in (self.k_list + self.k_os_list):
            for j in self.n_list:
                sum_x_in_expr = 0
                sum_x_out_expr = 0
                for i in self.n_list + [self.orig]:
                    if i in self.graph[j].keys():
                        sum_x_in_expr += self.x[i,j,k]
                for i in self.n_list + [self.dest]:
                    if i in self.graph[j].keys():
                        sum_x_out_expr += self.x[j,i,k]

                self.model.Add(sum_x_in_expr - sum_x_out_expr == 0)

        for k in (self.k_list + self.k_os_list):
            sum_x_d_expr = 0
            for i in (list(self.del_node.keys()) + [self.orig]):
                sum_x_d_expr += self.x[i,self.dest,k]
            
            self.model.Add(sum_x_d_expr == 1)
        
        # constraint 4: node must be visited once
        for i in self.n_list:
            sum_x_p_expr = 0
            for j in self.n_list + [self.dest]:
                if j in self.graph[i].keys():
                    for k in (self.k_list + self.k_os_list):
                        sum_x_p_expr += self.x[i,j,k]
            
            self.model.Add(sum_x_p_expr == 1)
        
        # constraint 5: pickup and delivery node must be visited by the same vehicle
        for k in (self.k_list + self.k_os_list):
            for i in list(self.pic_node.keys()):
                sum_x_pk_expr = 0
                sum_x_dl_expr = 0
                for j in self.all_n_list:
                    if j in self.graph[i].keys():
                        sum_x_pk_expr += self.x[i,j,k]
                    if (i + self.P) in self.graph[j].keys():
                        sum_x_dl_expr += self.x[j, (i + self.P), k]  
                
                self.model.Add(sum_x_pk_expr - sum_x_dl_expr == 0)
        

        # contraint 6: time continue
        for k in (self.k_list + self.k_os_list):
            for i, value in self.graph.items():
                for j in value.keys():
                    self.model.Add(self.t[i,k] + self.graph[i][j][0] * 1e2 - self.big_M * 1e2 * (1 - self.x[i,j,k]) <= self.t[j,k])
        
        
        # contraint 7: time on delivery node must be latter than pickup node
        for k in (self.k_list + self.k_os_list):
            for i in list(self.pic_node.keys()):
                self.model.Add((self.t[i,k] * 1e2) <= (self.t[i + self.P,k] * 1e2))
        
        # constraint 8: time window constraint
        self.tmp = []
        for k in (self.k_list + self.k_os_list):
            for i in list(self.pic_node.keys()):
                sum_x_pic_expr = 0
                for j in self.graph[i].keys():
                    sum_x_pic_expr += self.x[i,j,k]

                self.model.Add(self.pic_node[i]['tw'][0] * 1e2 - self.big_M * 1e2 * (1- sum_x_pic_expr) <= self.t[i,k])
                self.model.Add(self.pic_node[i]['tw'][1] * 1e2 + self.big_M * 1e2 * (1- sum_x_pic_expr) >= self.t[i,k])
        
        
        for k in (self.k_list + self.k_os_list):
            for i in list(self.del_node.keys()):
                sum_x_del_expr = 0
                for j in self.graph[i].keys(): 
                    sum_x_del_expr += self.x[i,j,k]
                self.model.Add(self.del_node[i]['tw'][0] * 1e2 - self.big_M * 1e2 * (1 - sum_x_del_expr) <= self.t[i,k])
                self.model.Add(self.del_node[i]['tw'][1] * 1e2 + self.big_M * 1e2 * (1 - sum_x_del_expr) >= self.t[i,k])
        
        # contraint 9: capacity continue
        
        for k in (self.k_list + self.k_os_list):
            for i in self.n_list + [self.orig]:
                for j in self.graph[i].keys():
                    if j in list(self.pic_node.keys()):
                        e = self.pic_node[j]['demand'] * 1e2
                        self.model.Add(self.s[i,k] + e - self.big_M * 1e2 * (1 - self.x[i,j,k]) <= self.s[j,k])
                        self.model.Add(self.s[i,k] + e + self.big_M * 1e2 * (1 - self.x[i,j,k]) >= self.s[j,k])
                    if j in list(self.del_node.keys()):
                        e = self.del_node[j]['demand'] * 1e2
                        self.model.Add(self.s[i,k] + e - self.big_M * 1e2 * (1 - self.x[i,j,k]) <= self.s[j,k])
                        self.model.Add(self.s[i,k] + e + self.big_M * 1e2 * (1 - self.x[i,j,k]) >= self.s[j,k])
        
        # contraint 10: capacity constraint

        for k in (self.k_list + self.k_os_list):
            for i in self.n_list:
                sum_x_c_expr = 0
                for j in self.graph[i].keys(): 
                    sum_x_c_expr += self.x[i,j,k]

                self.model.Add(self.q * 1e2 - self.big_M * 1e2 * (1 - sum_x_del_expr) >= self.s[i,k])
        

    def _set_objective(self):
        self.obj_expr_1 = self.model.IntVar(0, self.big_M, 'expr_1')

        # obj1
        sum_x_c_expr = 0
        sum_x_c_os_expr = 0

        for i, value in self.graph.items():
            for j in value.keys():
                for k in (self.k_list + self.k_os_list):
                    if k in self.k_list:
                        sum_x_c_expr += self.x[i,j,k] * int(20.14 * self.graph[i][j][1] * 1e4) # eliminate float 
                        
                    if k in self.k_os_list:
                        sum_x_c_os_expr += self.x[i,j,k] * int(20.14 * 2 * self.graph[i][j][1] * 1e4) # eliminate float 
                                
        self.obj_expr_1 = sum_x_c_expr + sum_x_c_os_expr 
        self.model.Minimize(self.obj_expr_1)
    
    def _optimize_model(self):
        self.model.SetTimeLimit(100*1000) #millisecond
        self.model.SetNumThreads(35)
        status = self.model.Solve()
        
        if status == pywraplp.Solver.OPTIMAL or status == pywraplp.Solver.FEASIBLE:
            print(f"obj1: {self.obj_expr_1.solution_value()/1e4}")

            for k in (self.k_list + self.k_os_list):
                print(f"vehicle_{k}: ")
                for i, value in self.graph.items():
                    for j in value.keys():
                        if self.x[i,j,k].solution_value() == 1:
                            print(f"x_{i}_{j}_{k}: {self.x[i,j,k].solution_value()}")
                print('******')
                for i, value in self.graph.items():
                    for j in value.keys():
                        if self.x[i,j,k].solution_value() == 1:
                            print(f"t_{i}_{k}: {self.t[i,k].solution_value()/1e2}")
                            print(f"t_{j}_{k}: {self.t[j,k].solution_value()/1e2}")
                print('******')
                for i, value in self.graph.items():
                    for j in value.keys():
                        if self.x[i,j,k].solution_value() == 1:
                            print(f"s_{i}_{k}: {self.s[i,k].solution_value()/1e2}")
                            print(f"s_{j}_{k}: {self.s[j,k].solution_value()/1e2}")
                print('--------------')

        else:
            if status == pywraplp.Solver.INFEASIBLE:
                print('infeasible')
            elif status == pywraplp.Solver.NOT_SOLVED:
                print('not solved')
            else:
                print('unknown problem')

    def model(self):
        print('=====create_model======')
        self._create_model()
        self._set_variable()
        self._set_constraint()
        print('=====create_objective======')
        self._set_objective()
        start_time = time.time()
        print('=====solve_model======')
        self._optimize_model()
        print(time.time() - start_time)

if __name__ == "__main__":
    ormodel = ORToolModelService()
    ormodel.model()
    
                 
        