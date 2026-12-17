from fastapi import HTTPException


def reject(code: str, status: int = 404):
    raise HTTPException(status_code=status, detail={"code": code})
