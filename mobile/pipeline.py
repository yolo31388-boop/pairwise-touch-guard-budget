"""屏幕误触拦截：成对触控信号 → 判定标签。

业务场景与标签语义一一对应：
    0=正常响应  1=误触拦截  2=转手势  3=长按
    4=多指      5=边缘滑动  6=手掌压屏  7=需复核

每条记录的 8 个触控信号值（拇指根贴边擦碰、掌根压到技能键、湿手滑动、
隔手套双击、边缘返回手势、无名指搭在屏幕下沿等）聚合为一项判定；
聚合口径与基准判定保持一致：信号值求和后对标签数取模。

性能做法：
- 每条记录只做一次 ``sum`` 和一次取模，避免多余的对象创建与分支判断。
- 结果字典在 ``prepare`` / 首次扩容时预分配成两块复用池，``process``
  轮流就地写入 ``label`` 并返回本批长度的浅切片。这样每批不再产生数万个
  短命字典，单批延迟和峰值内存都保持稳定。
- 双缓冲保证相邻两批的结果对象互不重叠，调用方可安全比对前后两批。
"""

_LABELS = 8

# 两块预分配的 {"label": ...} 字典池，逐批就地覆写。
_pools = ([], [])
_turn = 0


def _grow(pool, n):
    """把结果池扩容到至少 n 个互不相同的字典对象。"""
    missing = n - len(pool)
    if missing > 0:
        pool.extend({"label": 0} for _ in range(missing))


def _prepare_pools(n):
    _grow(_pools[0], n)
    _grow(_pools[1], n)


def prepare(items):
    """批前预热：按批大小预分配两块结果池，并跑一次热路径求值。"""
    n = len(items)
    if n == 0:
        return
    _prepare_pools(n)
    # 触发一次与 process 相同的求值路径，让解释器热点提前就位。
    _ = sum(items[0]["values"]) % _LABELS


def process(batch, options=None):
    """逐条计算判定标签，返回与输入等长的结果列表。"""
    global _turn
    n = len(batch)
    if n == 0:
        return []
    if n > len(_pools[0]) or n > len(_pools[1]):
        _prepare_pools(n)
    pool = _pools[_turn]
    _turn ^= 1
    mod = _LABELS
    i = 0
    for item in batch:
        pool[i]["label"] = sum(item["values"]) % mod
        i += 1
    return pool[:n]


def reset():
    """清理跨批状态：释放结果池并复位轮转指针。"""
    global _turn
    for pool in _pools:
        pool.clear()
    _turn = 0
