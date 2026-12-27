# -*- coding: utf-8 -*-
"""临时复现测试：行程追问状态劫持新话题 + 护栏降级 + 正常追问回归。验证后删除。

用例 0 为纯单元断言（零 LLM 零 DB）；其余为集成测试（真实 LLM + MySQL）。
用例 6 依赖 GLM 返回 topic_change 信号，可能抖动，FAIL 不阻塞。
"""
import asyncio
import sys

sys.path.insert(0, '.')

TEST_SID = "test-hijack-repro-001"


async def setup_pending_trip_state(sid=TEST_SID):
    from ai.intent_router import _save_session_state
    await _save_session_state(sid, {
        "intent": "trip",
        "intents": [{"intent": "trip", "confidence": 0.9, "primary": True}],
        "collected_params": {"days": 3},
        "interest_hints": [],
        "turn": 1,
    })


async def cleanup(sid=TEST_SID):
    from database import async_session_factory
    from sqlalchemy import text
    async with async_session_factory() as db:
        await db.execute(text("DELETE FROM chat_sessions WHERE session_id = :sid"), {"sid": sid})
        await db.execute(text("DELETE FROM chat_messages WHERE session_id = :sid"), {"sid": sid})
        await db.commit()


def test_predicates():
    """用例 0：护栏谓词的确定性验证（零 LLM 零 DB）。"""
    from ai.intent_router import _looks_like_new_request, _has_trip_signal

    checks = [
        (_looks_like_new_request("介绍一下潮汕的美食"), "介绍一下潮汕的美食 应判为新请求"),
        (not _has_trip_signal("介绍一下潮汕的美食"), "介绍一下潮汕的美食 不应有出行信号"),
        (_has_trip_signal("帮我规划3天行程"), "帮我规划3天行程 应有出行信号"),
        (_has_trip_signal("帮规划3天美食之旅"), "帮规划3天美食之旅 应有出行信号"),
        (_has_trip_signal("算了，重新帮我规划5天的"), "算了重新规划 应有出行信号（一票放行）"),
        (not _looks_like_new_request("从深圳出发"), "从深圳出发 是追问回答不是新请求"),
        (_looks_like_new_request("我想了解英歌舞"), "我想了解英歌舞 应判为新请求"),
    ]
    ok = True
    for passed, desc in checks:
        if not passed:
            print(f"[0] 谓词断言 FAIL: {desc}")
            ok = False
    print(f"[0] 护栏谓词        → {'PASS' if ok else 'FAIL'}")
    return ok


async def main():
    from ai.intent_router import route_intent, _get_session_state

    results = []

    # === 用例 0：谓词单元断言（不依赖 LLM/DB）===
    results.append(test_predicates())

    # === 用例 1：追问中切换话题 → 应逃逸 ===
    await setup_pending_trip_state()
    r = await route_intent(TEST_SID, "介绍一下潮汕的美食")
    ok1 = (r.intent in ("food", "chat", "heritage")) and not r.missing_params
    print(f"[1] 话题切换逃逸   intent={r.intent} missing={r.missing_params} "
          f"→ {'PASS' if ok1 else 'FAIL (follow_up=' + str(r.follow_up_question) + ')'}")
    results.append(ok1)
    await cleanup()

    # === 用例 2：追问中正常回答（城市）→ 应继续收集 ===
    await setup_pending_trip_state()
    r = await route_intent(TEST_SID, "从深圳出发")
    ok2 = (r.intent == "trip" and r.missing_params
           and "origin" not in r.missing_params)
    print(f"[2] 正常回答不误断 intent={r.intent} missing={r.missing_params} "
          f"follow_up={r.follow_up_question} → {'PASS' if ok2 else 'FAIL'}")
    results.append(ok2)
    await cleanup()

    # === 用例 3：追问中放弃（"算了"）→ 应逃逸 ===
    await setup_pending_trip_state()
    r = await route_intent(TEST_SID, "算了")
    ok3 = not r.missing_params or r.intent != "trip"
    print(f"[3] 放弃追问        intent={r.intent} missing={r.missing_params} "
          f"→ {'PASS' if ok3 else 'FAIL'}")
    results.append(ok3)
    await cleanup()

    # === 用例 4：全新会话第一句知识型问题 → 护栏保证绝不追问 ===
    sid4 = "test-hijack-repro-004"
    await cleanup(sid4)
    r = await route_intent(sid4, "介绍一下潮汕的美食")
    ok4 = not r.missing_params and r.intent != "trip"
    print(f"[4] 新会话知识型   intent={r.intent} missing={r.missing_params} "
          f"→ {'PASS' if ok4 else 'FAIL (follow_up=' + str(r.follow_up_question) + ')'}")
    results.append(ok4)
    await cleanup(sid4)

    # === 用例 5：追问中切话题 + 行程历史偏置 → 逃逸后不得复发 ===
    sid5 = "test-hijack-repro-005"
    await cleanup(sid5)
    from ai.agent_dispatcher import _persist_message
    await _persist_message(sid5, 'user', "帮我规划3天美食之旅")
    await _persist_message(sid5, 'assistant', "从哪里出发呢？")
    await setup_pending_trip_state(sid5)
    r = await route_intent(sid5, "介绍一下潮汕的美食")
    st = await _get_session_state(sid5)
    ok5 = (not r.missing_params and r.intent != "trip"
           and not (st and st.get("collected_params")))
    print(f"[5] 逃逸后防复发   intent={r.intent} missing={r.missing_params} "
          f"state_has_collected={bool(st and st.get('collected_params'))} "
          f"→ {'PASS' if ok5 else 'FAIL'}")
    results.append(ok5)
    await cleanup(sid5)

    # === 用例 6：追问中问知识型问题（"是谁发明"）→ 正则逃逸 ===
    # 曾依赖 LLM topic_change（抖动），现 _NEW_REQUEST_RE 已含"是谁|发明"，确定性逃逸
    sid6 = "test-hijack-repro-006"
    await cleanup(sid6)
    await setup_pending_trip_state(sid6)
    r = await route_intent(sid6, "英歌舞是谁发明的")
    ok6 = not r.missing_params or r.intent != "trip"
    print(f"[6] 知识型逃逸     intent={r.intent} missing={r.missing_params} "
          f"→ {'PASS' if ok6 else 'FAIL'}")
    results.append(ok6)
    await cleanup(sid6)

    # === 用例 7：正常行程请求回归 → 必须照常追问 origin ===
    sid7 = "test-hijack-repro-007"
    await cleanup(sid7)
    r = await route_intent(sid7, "帮我规划3天行程")
    ok7 = (r.intent == "trip" and r.missing_params
           and r.follow_up_question == "从哪里出发呢？")
    print(f"[7] 正常trip回归   intent={r.intent} missing={r.missing_params} "
          f"follow_up={r.follow_up_question} → {'PASS' if ok7 else 'FAIL'}")
    results.append(ok7)
    await cleanup(sid7)

    print("\nRESULT:", "ALL PASS" if all(results) else "SOME FAILED")


if __name__ == "__main__":
    asyncio.run(main())
