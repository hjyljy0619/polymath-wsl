# -*- coding: utf-8 -*-
"""InsightExtractor - 최소 구현"""
class InsightExtractor:
    def __init__(self, oracle=None, memory_palace=None):
        self.oracle = oracle
        self.memory = memory_palace
    def extract(self, text: str):
        return {"insights": []}
