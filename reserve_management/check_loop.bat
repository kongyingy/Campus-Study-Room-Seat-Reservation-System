@echo off
chcp 65001 >nul
title 过期预约自动清理

set BASE_PATH=D:\ky\lunwen\sj\Campus-Study-Room-Seat-Reservation-System
set PROJECT_PATH=%BASE_PATH%\reserve_management
set VENV_PATH=%BASE_PATH%\venv

cd /d %PROJECT_PATH%

:loop
cls
echo ========================================
echo        过期预约自动清理
echo ========================================
echo 当前时间：%date% %time%
echo 项目路径：%PROJECT_PATH%
echo ========================================
echo.

%VENV_PATH%\Scripts\python manage.py check_expired_bookings

echo.
echo 等待 60 秒后再次清理...
echo 按 Ctrl+C 退出
echo ========================================
timeout /t 60
goto loop