"""
文件上传 — 需登录认证的路由。
"""
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Request

from utils.upload import save_upload
from utils.response import success
from utils.dependencies import get_current_user
from utils.rate_limit import upload_limiter

router = APIRouter(tags=["文件上传"])


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    request: Request = None,
    current_user=Depends(get_current_user),
):
    """上传图片文件，返回可访问的 URL 路径。需要登录。

    前端使用 multipart/form-data，字段名 `file`。
    返回格式：{ code: 0, data: { url: "/uploads/images/202607/xxx.jpg" } }
    """
    # 速率限制
    key = f"user:{current_user.id}"
    if not await upload_limiter.allow(key):
        raise HTTPException(status_code=429, detail="上传频率过高，请稍后再试")

    if not file.filename:
        raise HTTPException(400, detail="请选择文件")

    rel_path = await save_upload(file, subdir="images")
    return success({"url": f"/uploads/{rel_path}"})
