import LYH_test from 'node:test'
import LYH_assert from 'node:assert/strict'
import { LYH_chooseLabels } from '../src/utils/LYH_atlasLayout.js'
function LYH_entry(LYH_name, LYH_x, LYH_priority, LYH_order=0) {
  return {el:LYH_name,rank:LYH_priority,order:LYH_order,rect:{left:LYH_x,right:LYH_x+50,top:12,bottom:34}}
}
LYH_test('近邻避让保留代表轮廓与独立站点',()=>{
  const LYH_items=[LYH_entry('门店',0,10),LYH_entry('广济桥',3,110),LYH_entry('站点',80,100)]
  LYH_assert.deepEqual([...LYH_chooseLabels(LYH_items,[])],['广济桥','站点'])
})
LYH_test('控件和边距留白优先，碰边后不遮挡',()=>{
  LYH_assert.deepEqual([...LYH_chooseLabels([LYH_entry('寺庙',54,10),LYH_entry('海岛',56,10)],[LYH_entry('',0,0).rect])],['海岛'])
})
LYH_test('同级地标在地图平移后仍按原始次序选择',()=>{
  const LYH_entries=[LYH_entry('A',0,10,1),LYH_entry('B',3,10,2)]
  LYH_assert.deepEqual([...LYH_chooseLabels(LYH_entries.reverse(),[])],['A'])
})
