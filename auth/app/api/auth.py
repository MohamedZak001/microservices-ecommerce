# only routers for the authentication apis like register login , ect
from fastapi import APIRouter, Depends, HTTPException, status

router = APIRouter()


@router.get("/register")
async def register():
    ...


@router.get("/login")
async def login():
    ...


@router.get("/logout")
async def logout():
    ...


@router.get("/refresh")
async def refresh():
    ...
