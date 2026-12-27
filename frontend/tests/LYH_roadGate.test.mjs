import LYH_test from 'node:test'
import LYH_assert from 'node:assert/strict'
import { LYH_coordinator, LYH_slot } from '../src/utils/LYH_roadGate.js'
LYH_test('三个窗口同向路段只发一次，反向独立，过期后重查',async()=>{
  let LYH_t=0, LYH_calls=0
  const LYH_q=new Map()
  const LYH_locks={request(LYH_k,LYH_fn){
    const LYH_p=(LYH_q.get(LYH_k)||Promise.resolve()).then(LYH_fn)
    LYH_q.set(LYH_k,LYH_p)
    return LYH_p
  }}
  const LYH_channels=[{},{},{}]
  const LYH_peers=LYH_channels.map(LYH_ch=>{
    LYH_ch.postMessage=LYH_data=>LYH_channels.filter(LYH_x=>LYH_x!==LYH_ch).forEach(LYH_x=>LYH_x.onmessage({data:LYH_data}))
    return LYH_coordinator(LYH_locks,LYH_ch,()=>LYH_t)
  })
  const LYH_query=async()=>({path:[[0,0],[1,1]],seconds:++LYH_calls})
  const LYH_values=await Promise.all(LYH_peers.map(LYH_p=>LYH_p('a-b',LYH_query,()=>true)))
  LYH_assert.deepEqual(LYH_values.map(LYH_v=>LYH_v.seconds),[1,1,1])
  await LYH_peers[1]('b-a',LYH_query,()=>true)
  LYH_t=30001
  await LYH_peers[2]('a-b',LYH_query,()=>true)
  LYH_assert.equal(LYH_calls,3)
})
LYH_test('等待后取消或限流都不放行，拒绝时退避',async()=>{
  let LYH_pause=0,LYH_ok=true
  LYH_assert.equal(await LYH_slot(async()=>({status:429}),()=>true,LYH_t=>{LYH_pause=LYH_t}),false)
  LYH_assert.ok(LYH_pause>=1400)
  LYH_assert.equal(await LYH_slot(async()=>{LYH_ok=false;return new Response('',{headers:{'X-LYH-Slot':'1'}})},()=>LYH_ok),false)
})

import { LYH_reliable, LYH_completeRoad } from '../src/utils/LYH_roadGate.js'
LYH_test('LYH_放行后异常和空结果均重排，只有完整道路计成功',async()=>{
  let LYH_n=0
  const LYH_road={path:[[116,23],[117,24]],seconds:120}
  const LYH_result=await LYH_reliable(async()=>{
    ++LYH_n
    if (LYH_n===1) throw new TypeError('interrupted')
    return LYH_road
  },()=>true,async()=>{})
  LYH_assert.equal(LYH_n,2)
  LYH_assert.equal(LYH_result,LYH_road)
  LYH_assert.equal(await LYH_reliable(async()=>({path:[],seconds:120}),()=>true,async()=>{}),null)
  LYH_assert.equal(LYH_completeRoad({...LYH_road,seconds:NaN}),false)
})
LYH_test('LYH_切换行程取消退避，不重复发车或采用过期回调',async()=>{
  let LYH_valid=true,LYH_n=0
  const LYH_result=await LYH_reliable(async()=>{LYH_n++;throw Error()},()=>LYH_valid,async()=>{LYH_valid=false})
  LYH_assert.equal(LYH_result,null)
  LYH_assert.equal(LYH_n,1)
  LYH_valid=true
  LYH_assert.equal(await LYH_reliable(async()=>{LYH_valid=false;return {path:[[0,0],[1,1]],seconds:1}},()=>LYH_valid),null)
})
LYH_test('LYH_持续失败不无限重试，网关错误不放行',async()=>{
  let LYH_n=0
  LYH_assert.equal(await LYH_reliable(async()=>{LYH_n++;return null},()=>true,async()=>{}),null)
  LYH_assert.equal(LYH_n,3)
  LYH_assert.equal(await LYH_slot(async()=>new Response('',{status:502}),()=>true,()=>{}),false)
})
LYH_test('LYH_先断连再超时仍可补齐，二次退避更长', async()=>{
  const LYH_wait=[]
  const LYH_road={path:[[116,23],[117,24]],seconds:10}
  const LYH_result=await LYH_reliable(async()=>{
    if(!LYH_wait.length) throw new TypeError()
    return LYH_wait.length===1 ? null : LYH_road
  },()=>true,async LYH_ms=>LYH_wait.push(LYH_ms))
  LYH_assert.deepEqual(LYH_wait,[850,2400])
  LYH_assert.equal(LYH_result,LYH_road)
})
