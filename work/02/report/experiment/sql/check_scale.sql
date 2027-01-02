-- Independent check without a Join. Only valid for the specified list generator.
SELECT CASE WHEN custkey % 5 < 3 THEN 'retail' ELSE 'enterprise' END AS segment,
       count(*) AS order_count
FROM tpch.sf10.orders
WHERE orderdate >= DATE '1995-01-01' AND custkey BETWEEN 1 AND {n}
GROUP BY 1 ORDER BY 1;
