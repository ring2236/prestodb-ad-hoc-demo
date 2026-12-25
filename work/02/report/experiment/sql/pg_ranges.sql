-- One statement, four independent, disjoint source reads with full coverage.
SELECT count(*), sum(orderkey), sum(custkey)
FROM (
 SELECT orderkey, custkey FROM pg.public.orders_sf1 WHERE orderkey < 1500000
 UNION ALL
 SELECT orderkey, custkey FROM pg.public.orders_sf1 WHERE orderkey >= 1500000 AND orderkey < 3000000
 UNION ALL
 SELECT orderkey, custkey FROM pg.public.orders_sf1 WHERE orderkey >= 3000000 AND orderkey < 4500000
 UNION ALL
 SELECT orderkey, custkey FROM pg.public.orders_sf1 WHERE orderkey >= 4500000
) x;
