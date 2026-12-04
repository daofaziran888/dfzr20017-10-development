"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。

场所试选是跨授徒/传习所的专项流程，使用独立语义路由，必须排在通用
``/api/{module}`` 动态路由之前注册，避免 /api/venue_trial/... 被动态匹配。
"""
from __future__ import annotations

from app.routers import resource, business, venue_trial

ROUTERS = [venue_trial, business, resource]
