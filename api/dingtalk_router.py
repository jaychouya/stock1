#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
钉钉命令路由与回复处理。
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

import requests


class DingTalkCommandHandler:
    """处理钉钉机器人命令并发送回复。"""

    def __init__(
        self,
        data_agent: Any,
        technical_agent: Any,
        trade_agent: Any,
        config_path: Optional[str] = None,
    ) -> None:
        self.data_agent = data_agent
        self.technical_agent = technical_agent
        self.trade_agent = trade_agent
        self.config_path = config_path or os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "config",
            "dingtalk.json",
        )
        self.config = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        default_config = {"webhook": "", "secret": "", "enable": True}
        if not os.path.exists(self.config_path):
            return default_config

        try:
            with open(self.config_path, "r", encoding="utf-8") as file:
                user_config = json.load(file)
            default_config.update(user_config)
        except Exception as exc:
            print(f"[DingTalkRouter] 读取配置失败: {exc}")
        return default_config

    def extract_message(self, payload: Dict[str, Any]) -> str:
        """从不同格式的钉钉消息体中提取文本内容。"""
        msg = (
            payload.get("text", {}).get("content")
            or payload.get("content", {}).get("text")
            or payload.get("content", {}).get("content")
            or payload.get("msg")
            or ""
        )
        msg = re.sub(r"@\S+", "", str(msg)).strip()
        return msg

    def resolve_reply_webhook(self, payload: Dict[str, Any]) -> str:
        """优先使用钉钉回调里的临时 sessionWebhook。"""
        return payload.get("sessionWebhook") or self.config.get("webhook", "")

    def send_reply(self, webhook: str, content: str) -> bool:
        if not webhook:
            return False

        try:
            response = requests.post(
                webhook,
                json={"msgtype": "text", "text": {"content": content}},
                headers={"Content-Type": "application/json"},
                timeout=10,
            )
            if response.status_code != 200:
                print(f"[DingTalkRouter] 回复失败，HTTP状态码: {response.status_code}")
                return False

            result = response.json()
            errcode = result.get("errcode", 0)
            if errcode != 0:
                print(f"[DingTalkRouter] 钉钉返回错误: {result}")
                return False
            return True
        except Exception as exc:
            print(f"[DingTalkRouter] 发送回复异常: {exc}")
            return False

    def handle(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """处理钉钉消息并尽量完成回复。"""
        message = self.extract_message(payload)
        content = self._dispatch_command(message)
        webhook = self.resolve_reply_webhook(payload)
        sent = self.send_reply(webhook, content)
        return {
            "content": content,
            "sent": sent,
            "webhook_used": bool(webhook),
            "message": message,
        }

    def _dispatch_command(self, message: str) -> str:
        if not message:
            return self._help_message("没有识别到你发送的指令。")

        normalized = self._normalize_message(message)
        intent, symbol = self._infer_intent(normalized)

        if intent == "help":
            return self._help_message()
        if intent == "status":
            return self._build_status_message()
        if intent == "hotspot":
            return self._build_hotspot_message()
        if intent == "positions":
            return self._build_positions_message()
        if intent == "analysis":
            if not symbol:
                return "请输入正确的股票代码，例如：分析 002594"
            return self._build_analysis_message(symbol)
        if intent == "buy":
            return self._handle_trade_command(message)
        if intent == "sell":
            return self._handle_trade_command(message)

        return self._help_message(f"暂不支持指令：{message}")

    def _normalize_message(self, message: str) -> str:
        normalized = str(message).strip().lower()
        normalized = normalized.replace("，", " ").replace(",", " ")
        normalized = normalized.replace("。", " ").replace("？", " ").replace("?", " ")
        normalized = re.sub(r"\s+", " ", normalized)
        return normalized

    def _contains_any(self, text: str, keywords: Tuple[str, ...]) -> bool:
        return any(keyword in text for keyword in keywords)

    def _infer_intent(self, message: str) -> Tuple[str, Optional[str]]:
        symbol = self._extract_symbol(message)

        if self._contains_any(message, ("help", "帮助", "菜单", "指令", "怎么用", "说明")):
            return "help", symbol

        if self._contains_any(message, ("买入", "买进", "建仓", "加仓", "补仓")):
            return "buy", symbol

        if self._contains_any(message, ("卖出", "卖掉", "清仓", "减仓", "止盈", "止损")):
            return "sell", symbol

        if self._contains_any(message, ("持仓", "仓位", "账户", "余额", "资产", "收益")):
            return "positions", symbol

        if self._contains_any(message, ("热点", "热门", "板块", "题材", "市场机会", "领涨")):
            return "hotspot", symbol

        if self._contains_any(message, ("状态", "运行", "正常吗", "在线", "健康", "system")):
            return "status", symbol

        if symbol and self._contains_any(
            message,
            ("分析", "看看", "看下", "看一看", "怎么样", "如何", "判断", "建议", "机会", "诊断"),
        ):
            return "analysis", symbol

        if symbol:
            return "analysis", symbol

        return "help", symbol

    def _extract_symbol(self, message: str) -> Optional[str]:
        matched = re.search(r"([0-9]{6})", message)
        return matched.group(1) if matched else None

    def _resolve_stock(self, symbol: str) -> Dict[str, Any]:
        for stock in getattr(self.technical_agent, "watch_list", []):
            if stock.get("code") == symbol:
                return stock
        return {"code": symbol, "name": "自定义股票", "price": 0.0}

    def _build_status_message(self) -> str:
        watch_list_count = len(getattr(self.technical_agent, "watch_list", []))
        balance = getattr(self.trade_agent, "balance", 0.0)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return (
            "系统状态\n"
            f"- API: 在线\n"
            f"- 数据采集Agent: 在线\n"
            f"- 技术分析Agent: 在线\n"
            f"- 交易执行Agent: 在线\n"
            f"- 监控股票数: {watch_list_count}\n"
            f"- 模拟资金: ¥{balance:,.2f}\n"
            f"- 更新时间: {now}"
        )

    def _build_hotspot_message(self) -> str:
        try:
            data = self.data_agent.collect_market_data()
        except Exception as exc:
            return f"查询热点失败：{exc}"

        sectors = data.get("hot_sectors") or []
        capital_flow = data.get("capital_flow") or {}
        if not sectors:
            return "当前没有获取到热点板块数据，请稍后再试。"

        lines = ["今日市场热点"]
        for index, sector in enumerate(sectors[:5], 1):
            name = sector.get("industry") or sector.get("name") or f"板块{index}"
            change = sector.get("change", 0)
            lines.append(f"{index}. {name} {change:+.2f}%")

        lines.append(
            "资金流向: 北向 {northbound:+.2f} / 主力 {main:+.2f}".format(
                northbound=float(capital_flow.get("northbound_in", 0) or 0),
                main=float(capital_flow.get("main_net_in", 0) or 0),
            )
        )
        return "\n".join(lines)

    def _build_analysis_message(self, symbol: str) -> str:
        stock = self._resolve_stock(symbol)
        try:
            result = self.technical_agent.analyze_stock(stock)
        except Exception as exc:
            return f"分析 {symbol} 失败：{exc}"

        indicators = result.get("indicators", {})
        return (
            f"个股分析 {result.get('code', symbol)} {result.get('name', '')}\n"
            f"- 当前价: ¥{float(result.get('price', 0) or 0):.2f}\n"
            f"- 涨跌幅: {float(result.get('change_percent', 0) or 0):+.2f}%\n"
            f"- 信号: {result.get('signal', '未知')}\n"
            f"- 评分: {float(result.get('score', 0) or 0):.1f}\n"
            f"- MACD: {indicators.get('macd', '未知')}\n"
            f"- KDJ: {indicators.get('kdj', '未知')}\n"
            f"- RSI: {indicators.get('rsi', '未知')}"
        )

    def _build_positions_message(self) -> str:
        try:
            result = self.trade_agent.get_positions()
        except Exception as exc:
            return f"查询持仓失败：{exc}"

        positions = result.get("positions") or {}
        lines = [
            "当前持仓",
            f"- 可用资金: ¥{float(result.get('balance', 0) or 0):,.2f}",
            f"- 总资产: ¥{float(result.get('total_value', 0) or 0):,.2f}",
        ]

        if not positions:
            lines.append("- 当前暂无持仓")
            return "\n".join(lines)

        for position in positions.values():
            lines.append(
                "- {symbol} {name} {qty}股 成本¥{price:.2f}".format(
                    symbol=position.get("symbol", "--"),
                    name=position.get("name", "--"),
                    qty=int(position.get("quantity", 0) or 0),
                    price=float(position.get("entry_price", 0) or 0),
                )
            )
        return "\n".join(lines)

    def _handle_trade_command(self, message: str) -> str:
        normalized = (
            message.strip()
            .replace("买进", "买入")
            .replace("建仓", "买入")
            .replace("加仓", "买入")
            .replace("补仓", "买入")
            .replace("卖掉", "卖出")
            .replace("清仓", "卖出")
            .replace("减仓", "卖出")
        )
        matched = re.match(r"^(买入|卖出)\s*([0-9]{6})(?:\s+(.+))?$", normalized)
        if not matched:
            return "交易指令格式不正确，例如：买入 002594 10% 或 卖出 002594 全部"

        action_text, symbol, amount_text = matched.groups()
        side = "buy" if action_text == "买入" else "sell"
        stock = self._resolve_stock(symbol)
        analysis = self.technical_agent.analyze_stock(stock)
        price = float(analysis.get("price", 0) or 0)
        if price <= 0:
            return f"{symbol} 当前价格不可用，暂时无法执行{action_text}。"

        quantity = self._calculate_quantity(side, symbol, price, amount_text)
        if quantity <= 0:
            if side == "buy":
                return (
                    f"当前资金不足以按 {amount_text or '10%'} 买入 1 手 {symbol}，"
                    "请提高仓位比例或换一只价格更低的股票。"
                )
            return f"{action_text}数量无效，请检查仓位指令，例如：{action_text} {symbol} 10%"

        order = {
            "symbol": symbol,
            "name": analysis.get("name") or stock.get("name", "未知股票"),
            "side": side,
            "price": price,
            "quantity": quantity,
            "strategy": "dingtalk_command",
        }
        result = self.trade_agent.place_order(order)
        if "error" in result:
            return f"{action_text}失败：{result['error']}"

        return (
            f"{action_text}已提交\n"
            f"- 股票: {result['symbol']} {result['name']}\n"
            f"- 价格: ¥{float(result['price']):.2f}\n"
            f"- 数量: {int(result['quantity'])}股\n"
            f"- 状态: {result['status']}\n"
            f"- 订单号: {result['order_id']}"
        )

    def _calculate_quantity(
        self,
        side: str,
        symbol: str,
        price: float,
        amount_text: Optional[str],
    ) -> int:
        amount_text = (amount_text or "").strip()

        if side == "sell":
            positions = self.trade_agent.get_positions().get("positions") or {}
            position = positions.get(symbol)
            if not position:
                return 0
            current_quantity = int(position.get("quantity", 0) or 0)
            if amount_text in ("", "全部"):
                return current_quantity
            ratio = self._parse_ratio(amount_text)
            if ratio is None:
                return 0
            quantity = int(current_quantity * ratio)
            return quantity if quantity > 0 else 0

        balance = float(getattr(self.trade_agent, "balance", 0) or 0)
        ratio = self._parse_ratio(amount_text or "10%")
        if ratio is None:
            return 0

        budget = balance * ratio
        lots = int(budget / price / 100)
        return lots * 100

    def _parse_ratio(self, amount_text: str) -> Optional[float]:
        amount_text = amount_text.strip()
        if not amount_text:
            return 0.1
        if amount_text.endswith("%"):
            try:
                value = float(amount_text[:-1]) / 100
            except ValueError:
                return None
            if 0 < value <= 1:
                return value
        return None

    def _help_message(self, prefix: Optional[str] = None) -> str:
        lines = []
        if prefix:
            lines.append(prefix)
        lines.extend(
            [
                "支持的指令：",
                "1. 热点",
                "2. 状态",
                "3. 持仓",
                "4. 分析 002594",
                "5. 买入 002594 10%",
                "6. 卖出 002594 全部",
                "7. 帮助",
            ]
        )
        return "\n".join(lines)
