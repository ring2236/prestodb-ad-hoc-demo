SELECT c.customer_group, count(*) AS order_count
FROM tpch.sf10.orders AS o
JOIN pg.public.{list} AS c ON o.custkey = c.custkey
WHERE o.orderdate >= DATE '1995-01-01'
GROUP BY c.customer_group
ORDER BY c.customer_group;
