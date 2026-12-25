CREATE TABLE pg.public.orders_sf1 AS
SELECT orderkey, custkey FROM tpch.sf1.orders;
