"""Compare read-only action queries and source clocks against the full recordings."""
import argparse
import json
from pathlib import Path

import numpy as np
from hand_pose_library import JOINTS
from hand_pose_library.recordings import TEMPLATES, lookup, progress
from hand_pose_library.transitions import rates

from archive import load_archive, sample_action


def timing(angles, stamps, frames):
    """Use each stream's hand clock. Repeated identical samples add no motion."""
    result = rates(angles, stamps, frames, JOINTS)
    dt = np.diff(stamps)
    i = int(dt.argmax())
    result.update(elapsed_ms=int(stamps[-1]-stamps[0])/1e6,
                  largest_gap_frames=frames[i:i+2].tolist(),
                  repeated_frames=frames[1:][dt == 0].tolist())
    return result


def audit_clip(item, raw):
    rows = item["rows"]
    start = rows["landmarks"]["start"]
    frames = raw["frame_index"]
    states, commands = raw["hand_state"], raw["hand_action"]
    state_time, command_time = raw["state_stamp_ns"], raw["action_stamp_ns"]
    n = item["frames"]
    if (not np.array_equal(frames, np.arange(start, start+n))
            or states.shape != (n, 20) or commands.shape != (n, 20)
            or state_time.shape != (n, 2) or command_time.shape != (n, 2)
            or not np.array_equal(states.round(5), rows["q"])):
        raise ValueError(f"Recording does not match preview for {item['id']}")

    for name, action in item["actions"].items():
        a, b = action["start"], action["end"]
        part = slice(a-start, b-start+1)
        result = dict(side=item["side"], name=name, template=item["id"], frames=[a, b])
        if "phase" in action:
            arc = progress(states[part])
            if not np.allclose(arc, rows[action["phase"]]["progress"], atol=1e-12, rtol=0):
                raise ValueError("Progress differs from recorded angles")
            for k in range(101):
                sample = sample_action(item, name, k/100)
                if sample["frame"] != a+lookup(arc, k/100):
                    raise ValueError("Progress lookup differs from recorded frame")
            result["state"] = timing(states[part], state_time[part, 1], frames[part])
            result["action"] = timing(commands[part], command_time[part, 1], frames[part])
        else:
            sample = sample_action(item, name)
            if sample["frame"] != a or not np.array_equal(sample["state"], states[a-start].round(5)):
                raise ValueError("Static pose differs from recording")
        yield result


def audit(root):
    items, _ = load_archive(root)
    actions = []
    for item in items:
        if item["actions"]:
            with np.load(root / item["side"] / item["id"] / "recording.npz") as raw:
                actions.extend(audit_clip(item, raw))
    if not actions:
        raise ValueError("No independently reviewed actions in this archive")
    return dict(hardware_enabled=False, actions=actions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--templates", type=Path, default=TEMPLATES)
    print(json.dumps(audit(parser.parse_args().templates), allow_nan=False, indent=2))
