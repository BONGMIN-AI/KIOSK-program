@echo off
chcp 65001 >nul
rem 예전 실행 파일 이름과의 호환용. 시연 실행과 같은 준비 상태를 사용한다.
call "%~dp02_시연모드_실행.bat" %*
