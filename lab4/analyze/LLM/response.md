# 代码分析结果

以下为本次代码审查得到的发现，之后以实际测试核对。

|编号|来源和位置|问题|验证|
|---|---|---|---|
|M1|seeded/campus/domain.py:92|eval 直接解释金额输入，允许表达式和任意代码执行；浮点乘法也会破坏金额精度。|使用安全输入 1+1 验证本应拒绝的表达式被当作金额，1/0 产生未受控异常。|
|M2|seeded/campus/auth.py:11|MD5 不使用 salt，且缺少密码派生成本；同一密码、不同盐仍得到相同摘要。|独立盐回归测试断言摘要不同。|
|M3|seeded/campus/mobile_api.py:302|字段读取使用未定义 field，正常整数输入也产生 NameError。|输入 {"id":7}，期望返回 7。|
|M4|baseline/campus/mobile.py:129|json.loads 可能抛出 RecursionError，_body 和 do_POST 都未处理；超深 JSON 会让请求处理线程异常结束。|Hypothesis 搜索深度，真实 HTTP 复现 RemoteDisconnected；修复后应返回 400，随后正常请求成功。|

SQL 核对：storage.fetch 的表名受固定集合限制；商品查询排序来自固定字典，筛选值进入绑定参数；日志查询的列名来自固定元组，字段值也使用绑定参数。所检查的这些位置未形成可控 SQL 片段，不将其报告为 SQL 注入。

优化：先记录位置与触发条件，再运行回归用例；请求解析问题补充到 HTTP 层验证，避免把函数异常误写成整个服务进程退出。扫描工具对 SQL 拼接的提示保留在原始结果中，另存误报判定。

Linux CI 首次运行发现：其解释器可解析 4096 层 JSON，仅捕获 RecursionError 不会统一限制深度。修改为解析前检查最多 128 层，并正确跳过字符串中的括号、引号和转义字符；保留 RecursionError 转换作为解析器异常处理。
