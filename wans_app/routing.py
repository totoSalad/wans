"""Routing is relative to the immutable, ordered steps of the current Issue."""
import argparse
from pathlib import Path
import shlex
import sys
from tempfile import NamedTemporaryFile


def command(*args):
    binary = sys.executable if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1] / "wans"
    return [str(binary), *args]


def instructions(steps, current):
    targets = "、".join(f"{idx}={steps[idx]['title']}" for idx in range(current + 1, len(steps)))
    return (f'后续节点（idx 从 0 开始）：{targets}。完成本步并准备推进时，'
            f'用 jump.idx 指定目标节点（默认顺序推进为 {current + 1}）；不带 ---system response--- 则停在当前节点。')



def jump_cli(argv):
    parser = argparse.ArgumentParser(prog="wans jump", description="登记本轮交付后的目标节点")
    parser.add_argument("run", type=Path, help="本轮上下文提供的目录")
    parser.add_argument("idx", type=int, help="目标 idx，从 0 开始")
    args = parser.parse_args(argv)
    try:
        current, count = map(int, (args.run / "bounds").read_text().split())
        if not current < args.idx < count:
            parser.error("目标 idx 必须指向当前工作流的后续节点")
        with NamedTemporaryFile(mode="w", dir=args.run, delete=False) as staging:
            staging.write(str(args.idx))
        Path(staging.name).replace(args.run / "target")
    except (OSError, ValueError):
        parser.error("找不到有效的运行上下文")
    print(f"已登记 idx={args.idx}，交付成功后生效")


def apply_cli_request(folder, result):
    target = folder / "target"
    if not target.exists():
        return result
    metadata = result.control.get("jump") or result.control.get("prd")
    reason = metadata.get("reason", "") if isinstance(metadata, dict) else ""
    idx = int(target.read_text())
    if "jump" in result.control and isinstance(metadata, dict) and (
            "idx" in metadata or "to" in metadata):
        raise ValueError("请只使用一种方式指定跳转目标")
    result.control["jump"] = {"idx": idx, "reason": reason}
    return result


def destination(steps, current, directive):
    if not isinstance(directive, dict):
        raise ValueError("跳转指令需要指定目标节点")
    if "idx" in directive:
        if "to" in directive or type(directive["idx"]) is not int:
            raise ValueError("jump.idx 须为整数，且不能与 jump.to 同时使用")
        target = directive["idx"] + 1
    else:
        target = directive.get("to")
    if isinstance(target, str):
        title = target.strip()
        if title.isdecimal():
            target = int(title)
        else:
            matches = [n + 1 for n in range(current + 1, len(steps))
                       if steps[n]["title"] == title]
            if len(matches) != 1:
                raise ValueError("跳转目标不存在或名称不唯一，请指定后续节点序号")
            target = matches[0]
    end = len(steps) + int(current == len(steps)-1 and "idx" in directive)
    if type(target) is not int or not current + 1 < target <= end:
        raise ValueError("跳转目标必须是当前工作流中的后续节点")
    reason = directive.get("reason", "")
    if not isinstance(reason, str):
        raise ValueError("跳转原因必须是文本")
    return target - 1, reason.strip()


def advance(issue, target, reason, at):
    source = issue["idx"]
    steps = issue["template"]["steps"]
    metadata = dict(source=source, target=target, reason=reason, at=at)
    detail = (f"从「{steps[source]['title']}」跳转到第 {target + 1} 步「{steps[target]['title']}」"
              if target < len(steps) else "最后节点交付完成")
    if reason:
        detail += "：" + reason
    issue["events"].append(dict(kind="jump", step=source, text=detail, **metadata))
    for idx in range(source + 1, target):
        issue.setdefault("skipped", {})[str(idx)] = metadata
        issue["events"].append(dict(kind="skipped", step=idx, text="已跳过 · " + detail, **metadata))
    issue.update(idx=target, updated=at)


def rewind(issue, target):
    # Clear current-pass badges while keeping previous jump records in the timeline.
    if "skipped" in issue:
        issue["skipped"] = {n: skip for n, skip in issue["skipped"].items() if int(n) < target}
    issue["idx"] = target
