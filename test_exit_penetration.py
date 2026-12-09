import sys
import os
sys.path.insert(0, r'c:\Users\mbuda\unity-game\Testing_Agent\Gaming-Agent')

from verify_agents import Level01Environment, UtilityAgent, quantize
import random

env = Level01Environment(r'c:\Users\mbuda\unity-game\Testing_Agent\Gaming-Agent\evidence\level_data.json')
print("Environment walls count:", len(env.walls))

agent = UtilityAgent(rng=random.Random(1), tie_breaker=0.001)
agent.dump_heatmap = lambda *args, **kwargs: None
agent.append_live_telemetry = lambda *args, **kwargs: None

state = env.reset()
exit_ticks = []
for tick in range(1, 1501):
    agent.observe(state)
    action, _ = agent.select_action(state)
    prev_pos = (state["playerX"], state["playerY"])
    state = env.step(action)
    curr_pos = (state["playerX"], state["playerY"])
    if curr_pos[0] >= 24.5 and prev_pos[0] < 24.5:
        print(f"Passed x=24.5 at tick {tick}: prev={prev_pos} -> curr={curr_pos}, action={action}, exitUnlocked={state['exitUnlocked']}")
    if curr_pos[0] >= 28.5:
        exit_ticks.append(tick)

print(f"Total ticks at or beyond exit: {len(exit_ticks)}, first tick: {exit_ticks[0] if exit_ticks else None}")
