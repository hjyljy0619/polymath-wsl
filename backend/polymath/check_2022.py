from pro_backtest_v35 import ProBacktesterV35
tester = ProBacktesterV35()
tester.fetch_data()
r2022 = tester.run_scenario('2022', '2022-01-01', '2022-12-31')
r2023 = tester.run_scenario('2023', '2023-01-01', '2024-01-01')
print(f"RESULT_2022: {r2022['Strategy']*100:.2f}%")
print(f"RESULT_2023: {r2023['Strategy']*100:.2f}%")
