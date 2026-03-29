
CREATE OR REPLACE FUNCTION get_time_shortest_path(
	IN map_name varchar,
	IN map_vertice varchar,
	IN origin_source_x float8,
	IN origin_source_y float8,
	IN origin_target_x float8,
	IN origin_target_y float8,
	OUT start_vid BIGINT,
	OUT end_vid BIGINT,
	OUT start_geo geometry,
	OUT end_geo geometry,
	OUT total_cost double precision,
	OUT path_km float8,
	OUT path geometry
)
RETURNS SETOF record AS
$BODY$
DECLARE 
	final_query TEXT;
BEGIN
final_query :=
	FORMAT($$
		WITH
		big_road AS (
			SELECT *
			FROM %1$s
			WHERE code::text LIKE '513%%'
			OR code::text LIKE '511%%'
		),
		source_line AS (
			SELECT
				geom AS line_geo, 
				source, --11254
				target, --246632
				maxspeed
			FROM big_road
			WHERE 
				ST_DWithin(geom, ST_SetSRID(ST_Point(%3$s, %4$s),4326),150)
			ORDER BY ST_Distance(geom, ST_SetSRID(ST_Point(%3$s, %4$s),4326)) LIMIT 1
		),
		source_point AS(
			SELECT
				ST_ClosestPoint(source_line.line_geo, ST_SetSRID(ST_MakePoint(%3$s, %4$s), 4326)) AS point_geo
			FROM source_line
		),
		target_line AS (
			SELECT 
				geom AS line_geo, 
				source, --167045
				target, --57792
				maxspeed
			FROM big_road
			WHERE 
				ST_DWithin(geom, ST_SetSRID(ST_Point(%5$s, %6$s),4326),150)
			ORDER BY ST_Distance(geom, ST_SetSRID(ST_Point(%5$s, %6$s),4326)) LIMIT 1
		),
		target_point AS(
			SELECT
				ST_ClosestPoint(target_line.line_geo, ST_SetSRID(ST_MakePoint(%5$s, %6$s), 4326)) AS point_geo
			FROM target_line
		),
		dijkstra AS (
			SELECT 
				dij.start_vid, 
				dij.end_vid,
				SUM(dij.cost) AS agg_cost,
				st_linemerge(st_union(roads.geom)) as path
			FROM
				source_line,
				target_line,
				pgr_dijkstra( 
					'SELECT id, source, target, cost, reverse_cost FROM %1$s',
					ARRAY[source_line.source,source_line.target], 
					ARRAY[target_line.source,target_line.target],
					true 
				) AS dij
				LEFT JOIN %1$s as roads ON (edge=id)
				GROUP BY (start_vid, end_vid) 
		),
		dijkstra_geom AS (
			SELECT
				dijkstra.*,
				geo_map_s.the_geom AS start_geo,
				geo_map_e.the_geom AS end_geo
			FROM 
				dijkstra
			LEFT JOIN %2$s as geo_map_s on dijkstra.start_vid =geo_map_s.id
			LEFT JOIN %2$s as geo_map_e on dijkstra.end_vid =geo_map_e.id
		),
		cost_table AS (
			SELECT
				dijkstra_geom.*,
				source_point.point_geo AS source_on_line,
				target_point.point_geo AS target_on_line,
				(SELECT ST_DistanceSphere(dijkstra_geom.start_geo, source_point.point_geo))/1000/s.maxspeed*60 as source_cost,
				(SELECT ST_DistanceSphere(dijkstra_geom.end_geo, target_point.point_geo))/1000/t.maxspeed*60 as target_cost
			FROM 
				dijkstra_geom,
				source_point,
				target_point,
				source_line AS s,
				target_line AS t
		)
		SELECT
			cost_table.start_vid,
			cost_table.end_vid,
			cost_table.start_geo,
			cost_table.end_geo,
			(cost_table.agg_cost + cost_table.source_cost + cost_table.target_cost) AS total_cost,
			ST_Length(path::GEOGRAPHY)/1000 AS path_km,
			cost_table.path
		FROM 
			cost_table
		ORDER BY total_cost
		LIMIT 1;
		   $$, 
		   map_name,
		   map_vertice,
		   origin_source_x,
		   origin_source_y,
		   origin_target_x,
		   origin_target_y
		  );
   RAISE notice '%', final_query;
   RETURN QUERY EXECUTE final_query;
END;
$BODY$
LANGUAGE 'plpgsql';


/*
（1）找距離起點最近道路
（2）找距離迄點最近道路
（3）計算兩條路起迄點組合的最短路徑
（4）處理起點與迄點到最近道路的投影
*/
DROP FUNCTION pgr_fromatob(character varying,float,float,float,float,text)
CREATE OR REPLACE FUNCTION pgr_fromatob(
	tbl varchar, st_x float, st_y float, ed_x float, ed_y float, cost_tag text,
	OUT status integer, 
	OUT st_vid integer, 
	OUT ed_vid integer, 
	OUT routing_cost float, 
	OUT routing_res geometry)
AS $BODY$
DECLARE 
	 v_st_ln geometry;--離起點最近的線 
	 v_ed_ln geometry;--離終點最近的線 
	 v_st_ln_pt geometry;--在v_st_line上距離起點最近的點 
	 v_ed_ln_pt geometry;--在v_ed_line上距離終點最近的點 
	 v_st_ln_s integer;--離起點最近線的起點
	 v_st_ln_t integer;--離起點最近線的終點
	 v_ed_ln_s integer;--距離終點最近線的起點
	 v_ed_ln_t integer;--距離終點最近線的終點
	 v_res geometry; --最短路徑結果
     v_res_st float;
     v_res_ed float;
     v_res_cost float;
	 v_final_cost float;
	 cost_st float;
	 cost_ed float;

BEGIN 
	-- find the nearest line by st
	EXECUTE 
	FORMAT($$
	SELECT geom, source, target FROM %1$s WHERE ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(%2$s, %3$s),4326), 500)
			ORDER BY ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(%2$s, %3$s),4326)) limit 1
	$$, tbl, st_x, st_y)
	INTO v_st_ln, v_st_ln_s, v_st_ln_t;
	
	-- find the nearest line by ed
	EXECUTE 
	FORMAT($$
	SELECT geom, source, target FROM %1$s 
	WHERE ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(%2$s, %3$s),4326), 500)
			ORDER BY ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(%2$s, %3$s),4326)) limit 1
	$$, tbl, ed_x, ed_y)
	INTO v_ed_ln, v_ed_ln_s, v_ed_ln_t;
	
	-- if the nearest line is not exised
	IF (v_st_ln IS null) OR (v_ed_ln IS null) THEN 
       	routing_cost := null;
		routing_res := null;
		st_vid:= null;
		ed_vid:= null;
		status:= 601;
		RETURN;
    END IF ; 
	
	IF (v_st_ln_s IS null) OR (v_ed_ln_s IS null) OR  (v_st_ln_t IS null) OR (v_ed_ln_t IS null)THEN 
       	routing_cost := null;
		routing_res := null;
		st_vid:= null;
		ed_vid:= null;
		status:= 602;
		RETURN;
    END IF ; 
	
	IF cost_tag = 'distance' THEN
		--Shortest Path, try different source and target combination
		--w.r.t distance
		EXECUTE 
		FORMAT($$
			SELECT t1.start_vid, t1.end_vid, SUM(cost) AS route_cost, ST_Linemerge(ST_Union(t2.geom))FROM pgr_dijkstra(
			'SELECT gid AS id, source AS source, target AS target,
			road_cost AS cost, rev_road_cost AS reverse_cost FROM %1$s',
			ARRAY[%2$s, %3$s], ARRAY[%4$s, %5$s], true)t1 LEFT JOIN %1$s t2 ON t1.edge=t2.gid
			GROUP BY t1.start_vid, t1.end_vid
			ORDER BY route_cost LIMIT 1
		$$, tbl, v_st_ln_s, v_st_ln_t, v_ed_ln_s, v_ed_ln_t)
		INTO v_res_st, v_res_ed, v_res_cost, v_res;
	END IF; 
	
	IF cost_tag = 'time' THEN
		--Shortest Path, try different source and target combination
		--w.r.t distance
		EXECUTE 
		FORMAT($$
			SELECT t1.start_vid, t1.end_vid, SUM(cost) AS route_cost, ST_Linemerge(ST_Union(t2.geom))FROM pgr_dijkstra(
			'SELECT gid AS id, source AS source, target AS target,
			road_time_cost AS cost, rev_road_time_cost AS reverse_cost FROM %1$s',
			ARRAY[%2$s, %3$s], ARRAY[%4$s, %5$s], true)t1 LEFT JOIN %1$s t2 ON t1.edge=t2.gid
			GROUP BY t1.start_vid, t1.end_vid
			ORDER BY route_cost LIMIT 1
		$$, tbl, v_st_ln_s, v_st_ln_t, v_ed_ln_s, v_ed_ln_t)
		INTO v_res_st, v_res_ed, v_res_cost, v_res;
	END IF; 
	-- find projection node on the nearest line (start point)
	SELECT ST_ClosestPoint(v_st_ln, ST_SetSRID(ST_MakePoint(st_x, st_y), 4326))INTO v_st_ln_pt;
	
	-- find projection node on the nearest line (end point)
	SELECT ST_ClosestPoint(v_st_ln, ST_SetSRID(ST_MakePoint(ed_x, ed_y), 4326))INTO v_ed_ln_pt;
	
	-- find projection node distance 
	SELECT ST_DistanceSphere(
			v_st_ln_pt, ST_SetSRID(ST_MakePoint(st_x, st_y), 4326))/1000 INTO cost_st;
	SELECT ST_DistanceSphere(
			v_ed_ln_pt, ST_SetSRID(ST_MakePoint(ed_x, ed_y), 4326))/1000 INTO cost_ed;
	
	IF cost_tag = 'time' THEN
		IF ((SELECT maxspeed FROM gis_osm_north_tw_car_roads WHERE geom = v_st_ln) > 0) THEN
			cost_st = cost_st/1000/(SELECT maxspeed FROM gis_osm_north_tw_car_roads WHERE geom = v_st_ln)*60;
		END IF;
		IF ((SELECT maxspeed FROM gis_osm_north_tw_car_roads WHERE geom = v_ed_ln) > 0) THEN
			cost_ed = cost_ed/1000/(SELECT maxspeed FROM gis_osm_north_tw_car_roads WHERE geom = v_ed_ln)*60;
		END IF;
		IF ((SELECT maxspeed FROM gis_osm_north_tw_car_roads WHERE geom = v_st_ln) = 0) THEN
			cost_st = cost_st/1000/40*60;
		END IF;
		IF ((SELECT maxspeed FROM gis_osm_north_tw_car_roads WHERE geom = v_ed_ln) = 0) THEN
			cost_ed = cost_ed/1000/40*60;
		END IF;
		
		v_final_cost = cost_st + v_res_cost + cost_ed;
	
	END IF;
	
	IF cost_tag = 'distance' THEN
		v_final_cost = cost_st + v_res_cost + cost_ed;
	END IF;
	
	IF (v_res IS null) THEN 
		routing_cost := null;
		routing_res := null;
		st_vid:= null;
		ed_vid:= null;
		status:= 603;
		RETURN;
	END IF;
	
	routing_cost := v_res_cost;
	routing_res := v_res;
	st_vid:= v_res_st;
	ed_vid:= v_res_ed;
	status:= 200;
END
$BODY$
LANGUAGE plpgsql VOLATILE STRICT

--test
--SELECT * FROM pgr_fromatob(
	--'gis_osm_north_tw_car_roads', 
	 --121.5139133, 25.007822, 121.746197, 25.132112, 'distance')

S--ELECT * FROM gis_order_data
