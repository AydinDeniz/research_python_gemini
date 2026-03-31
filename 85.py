import torch
import torch.nn as nn
import torch.optim as optim
import numpy as np
import random
import matplotlib.pyplot as plt
from collections import deque

# --- Hyperparameters ---
GAMMA = 0.95
LEARNING_RATE = 0.001
MEMORY_SIZE = 2000
BATCH_SIZE = 32
EPSILON_DECAY = 0.995
MIN_EPSILON = 0.01

# --- Neural Network Architecture ---
class DQN(nn.Module):
    def __init__(self, state_dim, action_dim):
        super(DQN, self).__init__()
        self.fc = nn.Sequential(
            nn.Linear(state_dim, 64),
            nn.ReLU(),
            nn.Linear(64, 64),
            nn.ReLU(),
            nn.Linear(64, action_dim)
        )

    def forward(self, x):
        return self.fc(x)

# --- 3D Environment ---
class DroneEnv:
    def __init__(self):
        self.reset()
        self.obstacle = np.array([5, 5, 5])
        self.target = np.array([10, 10, 10])

    def reset(self):
        self.drone_pos = np.array([0.0, 0.0, 0.0])
        return self._get_state()

    def _get_state(self):
        # State: [dx, dy, dz] to target and [dx, dy, dz] to obstacle
        return np.concatenate([self.target - self.drone_pos, self.obstacle - self.drone_pos])

    def step(self, action):
        # Actions: 0: +x, 1: -x, 2: +y, 3: -y, 4: +z, 5: -z
        move = np.zeros(3)
        idx = action // 2
        move[idx] = 1.0 if action % 2 == 0 else -1.0
        
        self.drone_pos += move
        
        # Calculate Reward
        dist_to_target = np.linalg.norm(self.target - self.drone_pos)
        dist_to_obs = np.linalg.norm(self.obstacle - self.drone_pos)
        
        reward = -0.1 # Step penalty
        done = False
        
        if dist_to_target < 1.0:
            reward = 100
            done = True
        elif dist_to_obs < 1.0:
            reward = -100
            done = True
        elif np.any(np.abs(self.drone_pos) > 15):
            done = True # Out of bounds
            
        return self._get_state(), reward, done

# --- Training Logic ---
env = DroneEnv()
model = DQN(6, 6)
optimizer = optim.Adam(model.parameters(), lr=LEARNING_RATE)
memory = deque(maxlen=MEMORY_SIZE)
epsilon = 1.0

def train_step():
    if len(memory) < BATCH_SIZE: return
    batch = random.sample(memory, BATCH_SIZE)
    states, actions, rewards, next_states, dones = zip(*batch)

    states = torch.FloatTensor(np.array(states))
    actions = torch.LongTensor(actions).unsqueeze(1)
    rewards = torch.FloatTensor(rewards)
    next_states = torch.FloatTensor(np.array(next_states))
    dones = torch.FloatTensor(dones)

    current_q = model(states).gather(1, actions).squeeze()
    next_q = model(next_states).max(1)[0].detach()
    target_q = rewards + (GAMMA * next_q * (1 - dones))

    loss = nn.MSELoss()(current_q, target_q)
    optimizer.zero_grad()
    loss.backward()
    optimizer.step()

# --- Main Loop & Visualization ---
plt.ion()
fig = plt.figure(figsize=(10, 7))
ax = fig.add_subplot(111, projection='3d')

for episode in range(100):
    state = env.reset()
    total_reward = 0
    path = [env.drone_pos.copy()]

    for t in range(50):
        # Epsilon-greedy action selection
        if random.random() < epsilon:
            action = random.randint(0, 5)
        else:
            with torch.no_grad():
                action = model(torch.FloatTensor(state)).argmax().item()

        next_state, reward, done = env.step(action)
        memory.append((state, action, reward, next_state, done))
        state = next_state
        total_reward += reward
        path.append(env.drone_pos.copy())

        train_step()
        if done: break

    epsilon = max(MIN_EPSILON, epsilon * EPSILON_DECAY)
    
    # Visualization
    ax.cla()
    path = np.array(path)
    ax.plot(path[:,0], path[:,1], path[:,2], label='Drone Path', color='blue')
    ax.scatter(*env.target, color='green', s=100, label='Target')
    ax.scatter(*env.obstacle, color='red', s=100, label='Obstacle')
    ax.set_xlim(-2, 12); ax.set_ylim(-2, 12); ax.set_zlim(-2, 12)
    ax.set_title(f"Episode {episode} | Reward: {total_reward:.2f} | Epsilon: {epsilon:.2f}")
    plt.pause(0.01)

plt.ioff()
plt.show()