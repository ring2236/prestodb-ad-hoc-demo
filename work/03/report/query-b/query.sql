SELECT orderstatus,
       count(*) AS order_count,
       sum(CAST(totalprice AS DECIMAL(18,2))) AS amount
FROM tpch.sf10.orders
WHERE orderdate >= DATE '1995-01-01'
GROUP BY orderstatus;
