@echo off
cd /d C:\Polymath\backend
python training\dataset_builder.py
python training\trainer_qlora.py
pause
