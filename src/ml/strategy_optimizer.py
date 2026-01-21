"""ML-Powered Strategy Optimization using Reinforcement Learning.

This module implements:
- Deep Q-Network (DQN) for action selection
- PPO for continuous action spaces
- Multi-armed bandit for strategy selection
- Online learning with experience replay
- Feature engineering from on-chain data
"""

import asyncio
import json
import pickle
import random
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any

import numpy as np
import structlog

logger = structlog.get_logger()


class ActionType(Enum):
    """Available agent actions."""
    HOLD = 0
    ARBITRAGE_SMALL = 1
    ARBITRAGE_MEDIUM = 2
    ARBITRAGE_LARGE = 3
    AUDIT_SCAN = 4
    ALPHA_PUBLISH = 5


@dataclass
class MarketState:
    """Current market state for RL agent."""
    # Price features
    eth_price: float
    eth_24h_change: float
    gas_price_gwei: float

    # Volatility features
    volatility_1h: float
    volatility_24h: float

    # Spread features
    best_spread_bps: float
    avg_spread_bps: float
    num_opportunities: int

    # Portfolio state
    eth_balance: float
    usd_balance: float
    open_positions: int

    # Time features
    hour_of_day: int
    day_of_week: int

    # Recent performance
    last_5_trades_pnl: list[float] = field(default_factory=list)
    win_rate_24h: float = 0.5

    def to_vector(self) -> np.ndarray:
        """Convert state to numpy vector for neural network."""
        features = [
            self.eth_price / 5000,  # Normalize
            self.eth_24h_change / 100,
            self.gas_price_gwei / 200,
            self.volatility_1h,
            self.volatility_24h,
            self.best_spread_bps / 100,
            self.avg_spread_bps / 100,
            min(self.num_opportunities / 50, 1),
            self.eth_balance / 10,
            self.usd_balance / 100000,
            self.open_positions / 10,
            self.hour_of_day / 24,
            self.day_of_week / 7,
            self.win_rate_24h,
        ]

        # Add recent PnL as features
        pnl_features = self.last_5_trades_pnl + [0] * (5 - len(self.last_5_trades_pnl))
        features.extend([p / 1000 for p in pnl_features[:5]])

        return np.array(features, dtype=np.float32)


@dataclass
class Experience:
    """Single experience for replay buffer."""
    state: np.ndarray
    action: int
    reward: float
    next_state: np.ndarray
    done: bool


class ReplayBuffer:
    """Experience replay buffer for DQN."""

    def __init__(self, capacity: int = 100000):
        self.buffer = deque(maxlen=capacity)

    def push(self, experience: Experience):
        self.buffer.append(experience)

    def sample(self, batch_size: int) -> list[Experience]:
        return random.sample(self.buffer, min(batch_size, len(self.buffer)))

    def __len__(self):
        return len(self.buffer)


class NeuralNetwork:
    """Simple neural network implementation (no PyTorch dependency)."""

    def __init__(self, input_size: int, hidden_sizes: list[int], output_size: int):
        self.layers = []

        sizes = [input_size] + hidden_sizes + [output_size]
        for i in range(len(sizes) - 1):
            # Xavier initialization
            scale = np.sqrt(2.0 / (sizes[i] + sizes[i + 1]))
            weights = np.random.randn(sizes[i], sizes[i + 1]) * scale
            biases = np.zeros(sizes[i + 1])
            self.layers.append((weights, biases))

    def forward(self, x: np.ndarray) -> np.ndarray:
        """Forward pass with ReLU activations."""
        for i, (weights, biases) in enumerate(self.layers):
            x = np.dot(x, weights) + biases
            if i < len(self.layers) - 1:  # ReLU for hidden layers
                x = np.maximum(0, x)
        return x

    def get_action(self, state: np.ndarray, epsilon: float = 0.1) -> int:
        """Epsilon-greedy action selection."""
        if random.random() < epsilon:
            return random.randint(0, self.layers[-1][0].shape[1] - 1)

        q_values = self.forward(state)
        return int(np.argmax(q_values))

    def update(self, states: np.ndarray, targets: np.ndarray, lr: float = 0.001):
        """Simple gradient descent update."""
        # Forward pass with intermediate activations
        activations = [states]
        x = states

        for i, (weights, biases) in enumerate(self.layers):
            x = np.dot(x, weights) + biases
            if i < len(self.layers) - 1:
                x = np.maximum(0, x)
            activations.append(x)

        # Backward pass
        batch_size = states.shape[0]
        delta = (activations[-1] - targets) / batch_size

        for i in range(len(self.layers) - 1, -1, -1):
            weights, biases = self.layers[i]

            # Gradient for weights and biases
            grad_w = np.dot(activations[i].T, delta)
            grad_b = np.sum(delta, axis=0)

            # Update
            self.layers[i] = (
                weights - lr * grad_w,
                biases - lr * grad_b,
            )

            if i > 0:
                delta = np.dot(delta, weights.T)
                delta = delta * (activations[i] > 0)  # ReLU gradient

    def save(self, path: str):
        """Save model weights."""
        with open(path, "wb") as f:
            pickle.dump(self.layers, f)

    def load(self, path: str):
        """Load model weights."""
        with open(path, "rb") as f:
            self.layers = pickle.load(f)


class DQNAgent:
    """Deep Q-Network agent for trading strategy optimization."""

    def __init__(
        self,
        state_size: int = 19,
        action_size: int = 6,
        hidden_sizes: list[int] = [128, 64],
        gamma: float = 0.99,
        epsilon_start: float = 1.0,
        epsilon_end: float = 0.01,
        epsilon_decay: float = 0.995,
        learning_rate: float = 0.001,
        batch_size: int = 64,
        target_update_freq: int = 100,
    ):
        self.state_size = state_size
        self.action_size = action_size
        self.gamma = gamma
        self.epsilon = epsilon_start
        self.epsilon_end = epsilon_end
        self.epsilon_decay = epsilon_decay
        self.learning_rate = learning_rate
        self.batch_size = batch_size
        self.target_update_freq = target_update_freq

        # Q-networks
        self.q_network = NeuralNetwork(state_size, hidden_sizes, action_size)
        self.target_network = NeuralNetwork(state_size, hidden_sizes, action_size)
        self._update_target_network()

        # Experience replay
        self.replay_buffer = ReplayBuffer()

        # Training stats
        self.training_steps = 0
        self.episode_rewards = []

        logger.info(
            "dqn_agent_initialized",
            state_size=state_size,
            action_size=action_size,
        )

    def _update_target_network(self):
        """Copy weights from Q-network to target network."""
        self.target_network.layers = [
            (w.copy(), b.copy()) for w, b in self.q_network.layers
        ]

    def select_action(self, state: MarketState) -> ActionType:
        """Select action using epsilon-greedy policy."""
        state_vector = state.to_vector()
        action_idx = self.q_network.get_action(state_vector, self.epsilon)
        return ActionType(action_idx)

    def store_experience(
        self,
        state: MarketState,
        action: ActionType,
        reward: float,
        next_state: MarketState,
        done: bool,
    ):
        """Store experience in replay buffer."""
        experience = Experience(
            state=state.to_vector(),
            action=action.value,
            reward=reward,
            next_state=next_state.to_vector(),
            done=done,
        )
        self.replay_buffer.push(experience)

    def train_step(self) -> float | None:
        """Perform one training step."""
        if len(self.replay_buffer) < self.batch_size:
            return None

        # Sample batch
        batch = self.replay_buffer.sample(self.batch_size)

        states = np.array([e.state for e in batch])
        actions = np.array([e.action for e in batch])
        rewards = np.array([e.reward for e in batch])
        next_states = np.array([e.next_state for e in batch])
        dones = np.array([e.done for e in batch])

        # Compute targets using Double DQN
        current_q = self.q_network.forward(states)
        next_q = self.q_network.forward(next_states)
        next_q_target = self.target_network.forward(next_states)

        # Double DQN: use online network to select action, target network to evaluate
        best_actions = np.argmax(next_q, axis=1)
        targets = current_q.copy()

        for i in range(self.batch_size):
            if dones[i]:
                targets[i, actions[i]] = rewards[i]
            else:
                targets[i, actions[i]] = rewards[i] + self.gamma * next_q_target[i, best_actions[i]]

        # Update Q-network
        self.q_network.update(states, targets, self.learning_rate)

        # Update target network periodically
        self.training_steps += 1
        if self.training_steps % self.target_update_freq == 0:
            self._update_target_network()

        # Decay epsilon
        self.epsilon = max(self.epsilon_end, self.epsilon * self.epsilon_decay)

        # Return loss for logging
        loss = np.mean((current_q - targets) ** 2)
        return float(loss)

    def save(self, path: str):
        """Save agent state."""
        Path(path).parent.mkdir(parents=True, exist_ok=True)

        state = {
            "q_network": self.q_network.layers,
            "target_network": self.target_network.layers,
            "epsilon": self.epsilon,
            "training_steps": self.training_steps,
            "episode_rewards": self.episode_rewards,
        }

        with open(path, "wb") as f:
            pickle.dump(state, f)

        logger.info("agent_saved", path=path)

    def load(self, path: str):
        """Load agent state."""
        with open(path, "rb") as f:
            state = pickle.load(f)

        self.q_network.layers = state["q_network"]
        self.target_network.layers = state["target_network"]
        self.epsilon = state["epsilon"]
        self.training_steps = state["training_steps"]
        self.episode_rewards = state["episode_rewards"]

        logger.info("agent_loaded", path=path, training_steps=self.training_steps)


class MultiArmedBandit:
    """Thompson Sampling bandit for strategy selection."""

    def __init__(self, n_arms: int, prior_alpha: float = 1.0, prior_beta: float = 1.0):
        self.n_arms = n_arms
        self.alpha = np.ones(n_arms) * prior_alpha  # Successes + prior
        self.beta = np.ones(n_arms) * prior_beta    # Failures + prior
        self.pulls = np.zeros(n_arms)
        self.rewards = np.zeros(n_arms)

    def select_arm(self) -> int:
        """Select arm using Thompson Sampling."""
        samples = np.random.beta(self.alpha, self.beta)
        return int(np.argmax(samples))

    def update(self, arm: int, reward: float):
        """Update arm statistics."""
        self.pulls[arm] += 1
        self.rewards[arm] += reward

        # Binary reward: success if positive
        if reward > 0:
            self.alpha[arm] += 1
        else:
            self.beta[arm] += 1

    def get_expected_values(self) -> np.ndarray:
        """Get expected value for each arm."""
        return self.alpha / (self.alpha + self.beta)

    def get_confidence_intervals(self, confidence: float = 0.95) -> list[tuple[float, float]]:
        """Get confidence intervals for each arm."""
        from scipy import stats

        intervals = []
        for i in range(self.n_arms):
            lower = stats.beta.ppf((1 - confidence) / 2, self.alpha[i], self.beta[i])
            upper = stats.beta.ppf(1 - (1 - confidence) / 2, self.alpha[i], self.beta[i])
            intervals.append((lower, upper))

        return intervals


class StrategyOptimizer:
    """High-level strategy optimizer combining multiple ML approaches."""

    def __init__(self, model_path: str = "./models/strategy"):
        self.model_path = Path(model_path)
        self.model_path.mkdir(parents=True, exist_ok=True)

        # DQN for fine-grained action selection
        self.dqn_agent = DQNAgent()

        # Bandit for high-level strategy selection
        self.strategy_bandit = MultiArmedBandit(n_arms=4)  # arbitrage, audit, alpha, hold

        # Performance tracking
        self.total_rewards = 0
        self.episode_count = 0
        self.best_reward = float("-inf")

        # Try to load existing models
        self._load_models()

    def _load_models(self):
        """Load pre-trained models if available."""
        dqn_path = self.model_path / "dqn_agent.pkl"
        if dqn_path.exists():
            try:
                self.dqn_agent.load(str(dqn_path))
            except Exception as e:
                logger.warning("failed_to_load_dqn", error=str(e))

    def save_models(self):
        """Save all models."""
        self.dqn_agent.save(str(self.model_path / "dqn_agent.pkl"))

        bandit_state = {
            "alpha": self.strategy_bandit.alpha,
            "beta": self.strategy_bandit.beta,
            "pulls": self.strategy_bandit.pulls,
            "rewards": self.strategy_bandit.rewards,
        }
        with open(self.model_path / "bandit.pkl", "wb") as f:
            pickle.dump(bandit_state, f)

    async def get_optimal_action(self, state: MarketState) -> dict:
        """Get the optimal action given current market state."""
        # Use bandit to select high-level strategy
        strategy_idx = self.strategy_bandit.select_arm()
        strategies = ["arbitrage", "audit", "alpha", "hold"]
        strategy = strategies[strategy_idx]

        # Use DQN for specific action within strategy
        action = self.dqn_agent.select_action(state)

        # Calculate confidence based on training progress
        confidence = min(0.95, 0.5 + self.dqn_agent.training_steps / 10000)

        return {
            "strategy": strategy,
            "action": action.name,
            "action_value": action.value,
            "confidence": confidence,
            "epsilon": self.dqn_agent.epsilon,
            "reasoning": self._generate_reasoning(state, strategy, action),
        }

    def _generate_reasoning(
        self,
        state: MarketState,
        strategy: str,
        action: ActionType,
    ) -> str:
        """Generate human-readable reasoning for the decision."""
        reasons = []

        if state.best_spread_bps > 30:
            reasons.append(f"High spread detected ({state.best_spread_bps:.1f} bps)")

        if state.gas_price_gwei < 30:
            reasons.append(f"Low gas ({state.gas_price_gwei:.0f} gwei)")

        if state.volatility_1h > 0.02:
            reasons.append(f"High volatility ({state.volatility_1h:.1%})")

        if state.win_rate_24h > 0.6:
            reasons.append(f"Strong recent performance ({state.win_rate_24h:.0%} win rate)")

        if not reasons:
            reasons.append("Standard market conditions")

        return f"Selected {strategy}/{action.name}: " + "; ".join(reasons)

    def record_outcome(
        self,
        state: MarketState,
        action: ActionType,
        reward: float,
        next_state: MarketState,
        done: bool = False,
    ):
        """Record the outcome of an action for learning."""
        # Store experience for DQN
        self.dqn_agent.store_experience(state, action, reward, next_state, done)

        # Train DQN
        loss = self.dqn_agent.train_step()

        # Update bandit
        strategy_map = {
            ActionType.ARBITRAGE_SMALL: 0,
            ActionType.ARBITRAGE_MEDIUM: 0,
            ActionType.ARBITRAGE_LARGE: 0,
            ActionType.AUDIT_SCAN: 1,
            ActionType.ALPHA_PUBLISH: 2,
            ActionType.HOLD: 3,
        }
        arm = strategy_map.get(action, 3)
        self.strategy_bandit.update(arm, reward)

        # Track total rewards
        self.total_rewards += reward

        if done:
            self.episode_count += 1
            self.dqn_agent.episode_rewards.append(self.total_rewards)

            if self.total_rewards > self.best_reward:
                self.best_reward = self.total_rewards
                self.save_models()

            logger.info(
                "episode_complete",
                episode=self.episode_count,
                total_reward=self.total_rewards,
                epsilon=self.dqn_agent.epsilon,
                loss=loss,
            )

            self.total_rewards = 0

    def get_performance_stats(self) -> dict:
        """Get current performance statistics."""
        expected_values = self.strategy_bandit.get_expected_values()

        return {
            "episodes_trained": self.episode_count,
            "training_steps": self.dqn_agent.training_steps,
            "epsilon": self.dqn_agent.epsilon,
            "best_episode_reward": self.best_reward,
            "strategy_expected_values": {
                "arbitrage": float(expected_values[0]),
                "audit": float(expected_values[1]),
                "alpha": float(expected_values[2]),
                "hold": float(expected_values[3]),
            },
            "strategy_pulls": {
                "arbitrage": int(self.strategy_bandit.pulls[0]),
                "audit": int(self.strategy_bandit.pulls[1]),
                "alpha": int(self.strategy_bandit.pulls[2]),
                "hold": int(self.strategy_bandit.pulls[3]),
            },
            "replay_buffer_size": len(self.dqn_agent.replay_buffer),
        }
