#!/usr/bin/env python3
"""Локальная проверка первой звуковой дорожки. Исходники остаются без изменений."""
import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

TOLERANCE = 0.10  # с, допуск для копий после кодирования
FILTERS = ("asetpts=N/SR/TB,silencedetect=noise=-45dB:d=2,"
           "astats=measure_perchannel=none:measure_overall=Number_of_samples,"
           "loudnorm=print_format=json")


def run(program, *args):
    try:
        result = subprocess.run([program, "-hide_banner", "-protocol_whitelist", "file", *args],
                                capture_output=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        raise ValueError(f"Не удалось запустить {program}") from exc
    if result.returncode:
        raise ValueError(f"{program} не смог прочитать дорожку целиком")
    return result


def measure(path):
    if not path.is_file() or not path.stat().st_size:
        raise ValueError("Файл пуст или недоступен")
    source = str(path.resolve())
    probe = run("ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                "stream=sample_rate,channels", "-of", "json", source)
    streams = json.loads(probe.stdout).get("streams")
    if not streams:
        raise ValueError("Аудиодорожка отсутствует")
    rate = int(streams[0].get("sample_rate") or 0)
    channels = int(streams[0].get("channels") or 0)
    if rate <= 0 or channels <= 0:
        raise ValueError("Не удалось определить параметры звука")

    log = run("ffmpeg", "-nostdin", "-nostats", "-xerror", "-i", source,
              "-map", "0:a:0", "-af", FILTERS, "-f", "null", "-").stderr
    counts = re.findall(r"\[Parsed_astats_[^\]]+\] Number of samples: (\d+)", log)
    stats = re.findall(r'\{\s*"input_i"\s*:[^{}]+\}', log)
    if len(counts) != 1 or not int(counts[0]) or len(stats) != 1:
        raise ValueError("Нет аудиоданных или невозможно измерить всю дорожку")
    seconds = int(counts[0]) / rate
    values = json.loads(stats[0])
    lufs, peak = float(values["input_i"]), float(values["input_tp"])
    if not math.isfinite(peak):
        raise ValueError("Дорожка полностью немая или сигнал некорректен")

    warnings = []
    target = -19 if channels == 1 else -16
    if not math.isfinite(lufs):
        lufs = None
        warnings.append("Для оценки LUFS слишком мало звука или уровень слишком низкий")
    elif channels <= 2 and abs(lufs - target) > 2:
        warnings.append(f"Громкость выходит за ориентир {target} LUFS ±2 LU")
    if peak > -1:
        warnings.append("Истинный пик выше −1 dBTP")
    pauses = []
    for end, length in re.findall(r"silence_end: ([\d.e+-]+) \| silence_duration: ([\d.e+-]+)", log):
        pauses.append({"start_s": max(0, round(float(end) - float(length), 3)),
                       "end_s": round(float(end), 3)})
    if pauses:
        warnings.append(f"Участков тише −45 дБ длительностью от 2 с — {len(pauses)}. Прослушайте их")
    return dict(file=str(path), duration_s=round(seconds, 6), channels=channels,
                sample_rate_hz=rate, lufs=lufs, true_peak_dbtp=peak, pauses=pauses, warnings=warnings)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Неверные аргументы. " + self.description + "\n")


def main():
    parser = Parser(description="Вызов — python3 audio_check.py PATH [--compare OTHER] [--json OUT]",
                    add_help=False, usage=argparse.SUPPRESS,
                    epilog="Код 0 — проверка пройдена, возможны предупреждения. "
                           "Код 1 — ошибка проверки. Код 2 — ошибка вызова или записи отчёта.")
    group = parser.add_argument_group("Параметры", __doc__)
    group.add_argument("-h", "--help", action="help", help="показать справку")
    group.add_argument("path", type=Path, metavar="PATH", help="аудиофайл")
    group.add_argument("--compare", type=Path, metavar="OTHER", help="сравнить длительность с копией")
    group.add_argument("--json", type=Path, metavar="OUT", help="создать новый файл отчёта")
    args = parser.parse_args()
    files, errors = [], []
    report = dict(files=files, errors=errors)
    for path in [args.path, args.compare]:
        if path is None:
            continue
        try:
            data = measure(path)
        except OSError:
            errors.append(f"{path.name} — не удалось открыть файл")
            continue
        except (ValueError, KeyError) as exc:
            errors.append(f"{path.name} — {exc}")
            continue
        files.append(data)
        level = "LUFS не измерены" if data["lufs"] is None else f"{data['lufs']:.2f} LUFS"
        print(f"{path.name} — {data['duration_s']:.3f} с, каналов {data['channels']}, "
              f"{data['sample_rate_hz']} Гц, {level}, истинный пик {data['true_peak_dbtp']:.2f} dBTP")
        for warning in data["warnings"]:
            print(f"  Внимание! {warning}")
        for pause in data["pauses"]:
            print(f"  Пауза {pause['start_s']:.3f}–{pause['end_s']:.3f} с")
    if len(files) == 2:
        delta = round(abs(files[0]["duration_s"] - files[1]["duration_s"]), 6)
        report.update(difference_s=delta, tolerance_s=TOLERANCE)
        print(f"Разница длительностей {delta:.6f} с при допуске {TOLERANCE:.2f} с")
        if delta > TOLERANCE:
            errors.append("Длительность копии отличается сверх допуска")
    for error in errors:
        print(f"Ошибка! {error}", file=sys.stderr)
    report["ok"] = not errors
    if args.json:
        try:
            with args.json.open("x", encoding="utf-8") as out:
                json.dump(report, out, ensure_ascii=False, allow_nan=False, indent=2)
                out.write("\n")
        except OSError:
            print(f"Не удалось создать отчёт {args.json}. Проверьте каталог и выберите свободное имя.", file=sys.stderr)
            return 2
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
