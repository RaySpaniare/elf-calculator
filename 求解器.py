# -*- coding: utf-8 -*-
'''
@File    :   求解器.py
@Time    :   2026-12-26
@Desc    :   使用短算术程序依次构造 Kaggle Santa 2026 的多个目标值。每题从
             CSV 读取整数寄存器初值、目标、值域及寄存器上限。枚举多种进制和目标
             遍历方向，在寄存器缓存上优先寻找一步运算，其次复用前一目标或较长
             进制前缀。可选读取官方示例解，通过反向追踪指令依赖删去无效计算。
             独立解释器重放所选程序的每条指令，核对寄存器边界、精确整除、
             非零正整数值域、目标覆盖、指令数及字节限制，最终输出 UTF-8 CSV
             并统计总指令数。求解策略不证明全局最优。
@Notice  :   Python 3.9+ 标准库。正式比赛数据应由具备访问权的用户提供。
'''
import csv
from dataclasses import dataclass
import json
from pathlib import Path
import sys


@dataclass(frozen=True)
class Puzzle:
    id: str
    seeds: tuple
    goals: tuple
    limit: int
    registers: int = 48


def simulate(puzzle, program):
    """独立重放并记录每个目标第一次出现的时间。"""
    if len(program) > 4096:
        raise ValueError(f"{puzzle.id}: program exceeds 4096 instructions")
    registers = list(puzzle.seeds) + [None] * (puzzle.registers - len(puzzle.seeds))
    pending = set(puzzle.goals).difference(puzzle.seeds)
    first_hit = set()
    for index, (op, left, right, dest) in enumerate(program):
        if any(type(reg) is not int or not 0 <= reg < puzzle.registers
               for reg in (left, right, dest)):
            raise ValueError(f"{puzzle.id}: invalid register at {index}")
        a, b = registers[left], registers[right]
        if a is None or b is None:
            raise ValueError(f"{puzzle.id}: undefined register at {index}")
        if op == "+":
            result = a + b
        elif op == "-":
            result = a - b
        elif op == "*":
            result = a * b
        elif op == "/" and a % b == 0:
            result = a // b
        else:
            raise ValueError(f"{puzzle.id}: invalid operation at {index}")
        if not 0 < result <= puzzle.limit:
            raise ValueError(f"{puzzle.id}: invalid value at {index}")
        registers[dest] = result
        if result in pending:
            pending.remove(result)
            first_hit.add(index)
    if pending:
        raise ValueError(f"{puzzle.id}: missed {len(pending)} targets")
    if len(encode(program).encode("utf-8")) > 131_072:
        raise ValueError(f"{puzzle.id}: program exceeds CSV cell byte limit")
    return first_hit


def prune(puzzle, program):
    """保留首次产出目标所依赖的定义，丢弃死写入。"""
    required = simulate(puzzle, program)
    live = set()
    result = []
    for index in range(len(program) - 1, -1, -1):
        instruction = program[index]
        _, left, right, dest = instruction
        if dest in live or index in required:
            result.append(instruction)
            live.discard(dest)
            live.update((left, right))
    return result[::-1]


class Calculator:
    def __init__(self, puzzle, base):
        self.registers = list(puzzle.seeds) + [None] * (puzzle.registers - len(puzzle.seeds))
        self.slots = {value: position for position, value in enumerate(puzzle.seeds)}
        self.program = []
        self.age = [0] * len(puzzle.seeds) + [-1] * (puzzle.registers - len(puzzle.seeds))
        self.pinned = set()
        self.covered = set(puzzle.seeds)
        self.base = min(base, puzzle.limit)

    def write(self, op, a, b, value, protect=None):
        existing = self.slots.get(value)
        if existing is not None:
            return existing
        left, right = self.slots[a], self.slots[b]
        dest = min(
            (i for i, old in enumerate(self.registers)
             if i not in self.pinned and (protect is None or old != protect)),
            key=self.age.__getitem__,
        )
        old = self.registers[dest]
        if self.slots.get(old) == dest:
            self.slots.pop(old)
        self.age[left] = self.age[right] = self.age[dest] = len(self.program)
        self.program.append((op, left, right, dest))
        self.registers[dest] = value
        self.slots[value] = dest
        self.covered.add(value)
        return dest

    def palette(self, seed):
        """构造 1 与进制数字。保留至少六个工作寄存器。"""
        self.pinned.add(self.write("/", seed, seed, 1))
        for digit in range(2, min(self.base, len(self.registers) - 6) + 1):
            instruction = self.direct(digit)
            if instruction is None:
                instruction = ("+", digit - 1, 1)
            self.pinned.add(self.write(*instruction, digit))

    def direct(self, target):
        """查看当前寄存器中是否有一步精确运算。"""
        available = self.slots
        for a in available:
            if a < target and target - a in available:
                return "+", a, target - a
            if a + target in available:
                return "-", a + target, a
            if a > 1 and target % a == 0 and target // a in available:
                return "*", a, target // a
            if a * target in available:
                return "/", a * target, a
        return None

    def build(self, target, protect=None):
        if target in self.slots:
            return
        instruction = self.direct(target)
        if instruction:
            self.write(*instruction, target, protect)
            return

        # 从已在寄存器中的最长前缀开始，通过 Horner 递推构造目标。
        digits = []
        prefix = target
        while prefix not in self.slots:
            prefix, digit = divmod(prefix, self.base)
            digits.append(digit)
        for digit in reversed(digits):
            product = prefix * self.base
            value = product + digit
            if value not in self.slots:
                instruction = self.direct(value)
                if instruction:
                    self.write(*instruction, value, protect)
                else:
                    self.write("*", prefix, self.base, product, protect)
                    if digit:
                        self.write("+", product, digit, value, protect)
            prefix = value

    def cover(self, target, bridge):
        if target in self.covered:
            return
        instruction = self.direct(target)
        if instruction:
            self.write(*instruction, target)
            return
        if bridge:
            anchor = min(self.slots, key=lambda item: abs(target - item))
            delta = abs(target - anchor)
            if 0 < delta < target // 8:
                self.build(delta, protect=anchor)
                if anchor < target:
                    self.write("+", anchor, delta, target)
                else:
                    self.write("-", anchor, delta, target)
                return
        self.build(target)


def encode(program):
    return json.dumps(program, separators=(",", ":"))


def solve(puzzle, baseline=None):
    if set(puzzle.goals).issubset(puzzle.seeds):
        return []
    limit = puzzle.limit
    best = prune(puzzle, baseline) if baseline is not None else None
    settings = [(2, False, False), (3, True, False), (4, False, False),
                (5, True, True), (8, True, False), (10, True, True),
                (12, False, False), (16, True, True), (24, True, False)]
    for radix, bridge, reverse in settings:
        if not 2 <= radix <= min(limit, puzzle.registers - 6):
            continue
        machine = Calculator(puzzle, radix)
        machine.palette(puzzle.seeds[0])
        goals = sorted(puzzle.goals, reverse=reverse)
        for target in goals:
            machine.cover(target, bridge)
        if len(machine.program) > 4096:
            continue
        candidate = prune(puzzle, machine.program)
        if best is None or len(candidate) < len(best):
            best = candidate
    if best is None:
        raise ValueError(f"{puzzle.id}: no solution within instruction limit")
    return best


def read_puzzles(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [
            Puzzle(row["id"], tuple(json.loads(row["starting_values"])),
                   tuple(json.loads(row["targets"])), int(row["value_limit"]),
                   int(row["registers"]))
            for row in csv.DictReader(handle)
        ]


def run_csv(path, output, sample=None, official=False):
    puzzles = read_puzzles(path)
    if len({puzzle.id for puzzle in puzzles}) != len(puzzles):
        raise ValueError("duplicate puzzle IDs")
    if official and {puzzle.id for puzzle in puzzles} != {f"scored_{i:04d}" for i in range(1, 1001)}:
        raise ValueError("puzzles.csv must contain all 1,000 scored IDs")
    baselines = {}
    if sample is not None and sample.is_file():
        with sample.open(encoding="utf-8-sig", newline="") as handle:
            baselines = {row["id"]: json.loads(row["program"]) for row in csv.DictReader(handle)}
    rows = []
    for puzzle in puzzles:
        program = solve(puzzle, baselines.get(puzzle.id))
        simulate(puzzle, program)
        rows.append((puzzle.id, encode(program), len(program)))
    output = Path(output)
    temporary = output.with_suffix(output.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("id", "program"))
        writer.writerows((identifier, code) for identifier, code, _ in rows)
    temporary.replace(output)
    total = sum(length for _, _, length in rows)
    print(f"Validated {len(rows)} programs; {total:,} instructions; {output}")
    return total


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
    run_csv(folder / "puzzles.csv", Path.cwd() / "submission.csv",
            folder / "sample_submission.csv", official=True)
