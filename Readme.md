# PDPTW System with Fairness

## 1. Overview

This project integrates:

- **Data Infrastructure (GIS + Routing Engine)**
- **Optimization Model (PDPTW with Fairness)**
- **Algorithm Pipeline (OR-Tools + ALNS)**

It provides a structured backend for an **AI Agent** to perform:

- Intelligent dispatching
- Route optimization
- Solution explanation
- Scenario analysis

---

## 2. Data Infrastructure

### 2.1 Spatial Database (PostGIS)

- Database: PostgreSQL (v14+)
- Extension: PostGIS (v3.2+)
- Dataset: OpenStreetMap (Taiwan)
- Coordinate System: SRID 4326 (WGS84)

Used for:

- Geospatial queries
- Distance calculation
- Road network modeling

---

### 2.2 Routing Engine

- Tool: pgRouting
- Input: road network (OSM)
- Output: distance / travel time matrix

---

### 2.3 Data Pipeline

The system transforms raw location data into optimized routes:

1. **Request Generation**
   - Generate pickup & delivery tasks
   - Assign time windows

2. **Geocoding**
   - Convert addresses → (lat, lon)

3. **Routing Matrix**
   - Compute travel time / cost using pgRouting

4. **Optimization**
   - Solve PDPTW using OR-Tools

5. **Refinement**
   - Improve solution via ALNS (Adaptive Large Neighborhood Search)

---

## 3. Problem Definition

We solve a **Pickup and Delivery Problem with Time Windows (PDPTW)** with:

- Mixed fleet:
  - Owned vehicles (`Ka`)
  - Outsourced vehicles (`Kb`)
- Fairness objective for owned drivers

### Objectives

1. Minimize total routing cost  
2. Minimize income inequality among owned drivers  

---

## 4. Model Formulation

### 4.1 Sets

- $K = K_a ∪ K_b$ : vehicles  
- $N = P ∪ D$ : nodes  
  - $P$: pickup  
  - $D$: delivery  
- $G$ : feasible arcs  

### 4.2 Decision Variables

- $x_{ijk} ∈ {0,1}$ : vehicle $k$ travels from $i → j$  
- $t_{ik}$ : arrival time  
- $s_{ik}$ : vehicle load  
- $g, h$ : max / min income (owned vehicles)

---

### 4.3 Objectives

#### 1: Minimize Routing Cost

$\min \sum_{k \in K_a, k' \in K_b} \sum_{(i,j)\in G} c_{ij}(w_k x_{ijk} + w_{k'} x_{ijk'})$ 


#### 2: Minimize Income Inequality

$\min (g - h)$

---

### 4.4 Constraints

#### Flow Conservation

$\sum_{j \in N \cup \{2n+1\}} x_{0jk} = 1 \quad \forall k \in K$

Vehicle starts from depot

$\sum_{i \in N \cup \{0\}} x_{ijk} - \sum_{i \in N \cup \{2n+1\}} x_{jik} = 1 \quad \forall j \in N, \forall k \in K$

Flow balance at each node

$\sum_{i \in D \cup \{0\}} x_{i,2n+1,k} = 1 \quad \forall k \in K$

Vehicle returns to depot

#### Pickup–Delivery Assignment

$\sum_{j \in N \cup \{2n+1\}} \sum_{k \in K} x_{ijk} = 1 \quad \forall i \in N$

Each request must be served

$\sum_{j} x_{ijk} - \sum_{j} x_{n+i,j,k} = 0 \quad \forall i \in P, \forall k \in K$

Same vehicle serves pickup and delivery

#### Time Continuity

$t_{ik} + d_{ij} - M(1 - x_{ijk}) \le t_{jk} \quad \forall k \in K, (i,j)\in G$

If arc (i,j) is used, time must propagate correctly.

#### Time Window Constraints

$l_i - M(1 - \sum x_{ijk}) \le t_{ik} \le u_i + M(1 - \sum x_{ijk})$

Enforces arrival within time window if node is visited.

#### Pickup Before Delivery

$t_{ik} \le t_{n+i,k} \quad \forall i \in P, \forall k \in K$

Delivery must happen after pickup.

#### Load Continuity

$s_{ik} + e_j - M(1 - x_{ijk}) \le s_{jk}$

Load evolves along route.


#### Capacity Constraint

$0 \le s_{ik} \le q$

Vehicle load must not exceed capacity.

#### Fairness Constraints

For each owned vehicle:

Upper bound (g)
$\sum_{j \in D} \left(\sum_{i \in N} x_{ijk} \cdot r_j \right) + \sum_{(i,j)\in G} c_{ij} w_k x_{ijk} \le g
\quad \forall k \in K_a$

Lower bound (h)
$\sum_{j \in D} \left(\sum_{i \in N} x_{ijk} \cdot r_j \right) + \sum_{(i,j)\in G} c_{ij} w_k x_{ijk} \ge h
\quad \forall k \in K_a$

Ensures:
- Each owned driver’s income is bounded
- Enables minimizing income gap

#### Variable Domain

$x_{ijk} \in \{0,1\}$


## 5. System Pipeline (End-to-End)
```
Requests → Geocoding → Routing Matrix → PDPTW Solver → ALNS Refinement → Final Routes
```

---

## 6. Designed for AI Agent Integration

This system supports:

### Explanation
- Why a constraint exists  
- Why a solution is chosen  

### Analysis
- Cost vs fairness trade-off  
- Fleet utilization  
- Route efficiency  

### Debugging
- Infeasible cases  
- Time window violations  
- Capacity overflow  

### Agent Capabilities
- Query model behavior  
- Run optimization  
- Interpret results  
- Compare scenarios  

---

## 7. Summary

This project combines:

- **GIS + routing infrastructure**
- **Mathematical optimization (PDPTW)**
- **Heuristic algorithms (ALNS)**

to build a **decision engine** that is:

- Optimizable  
- Explainable  
- Agent-ready  

---

## 8. Setup FAQ: PostgreSQL + PostGIS + OSM

### Install PostgreSQL

Download:  
https://www.enterprisedb.com/downloads/postgres-postgresql-downloads

During installation:

- Set **installation path**
- Set **postgres password**
- Use default **port 5432**

---

### 2. Install PostGIS

- Install **PostGIS bundle (.exe)** (match PostgreSQL version)

Check availability:

```sql
SELECT name, default_version, installed_version
FROM pg_available_extensions
WHERE name = 'postgis';
```