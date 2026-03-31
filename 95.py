import networkx as nx
import matplotlib.pyplot as plt
import random
import numpy as np

class UrbanTrafficSimulator:
    def __init__(self, grid_size=(5, 5)):
        """
        Initializes a city grid where nodes are intersections and edges are roads.
        """
        self.grid_size = grid_size
        self.graph = nx.grid_2d_graph(*grid_size)
        self.graph = self.graph.to_directed() # Traffic flows in both directions
        
        # Initialize road attributes: Capacity, Free-flow time, and current Volume
        for u, v in self.graph.edges():
            self.graph[u][v]['capacity'] = random.randint(50, 150)
            self.graph[u][v]['free_flow_time'] = random.uniform(1.0, 5.0)
            self.graph[u][v]['volume'] = 0
            self.graph[u][v]['weight'] = self.graph[u][v]['free_flow_time']

    def bpr_function(self, free_flow_time, volume, capacity, alpha=0.15, beta=4.0):
        """
        Calculates travel time based on the Bureau of Public Roads formula.
        """
        return free_flow_time * (1 + alpha * (volume / capacity) ** beta)

    def update_edge_weights(self):
        """
        Updates the 'weight' (travel time) of every road based on current congestion.
        """
        for u, v in self.graph.edges():
            data = self.graph[u][v]
            data['weight'] = self.bpr_function(
                data['free_flow_time'], 
                data['volume'], 
                data['capacity']
            )

    def simulate_traffic(self, num_trips=500):
        """
        Simulates random trips and assigns them to the shortest paths.
        """
        nodes = list(self.graph.nodes())
        for _ in range(num_trips):
            start = random.choice(nodes)
            end = random.choice(nodes)
            if start == end: continue
            
            try:
                # Find shortest path based on current travel times (weights)
                path = nx.shortest_path(self.graph, source=start, target=end, weight='weight')
                
                # Increment volume along the path
                for i in range(len(path) - 1):
                    self.graph[path[i]][path[i+1]]['volume'] += 1
            except nx.NetworkXNoPath:
                continue
        
        self.update_edge_weights()

    def visualize_congestion(self):
        """
        Plots the city graph, coloring roads by their congestion level.
        """
        pos = {node: node for node in self.graph.nodes()}
        edges = self.graph.edges()
        
        # Calculate congestion ratio (Volume / Capacity)
        congestion = [self.graph[u][v]['volume'] / self.graph[u][v]['capacity'] for u, v in edges]
        
        plt.figure(figsize=(10, 8))
        nx.draw(self.graph, pos, node_size=50, node_color='black', with_labels=False)
        
        # Draw edges with colors representing congestion
        ec = nx.draw_networkx_edges(
            self.graph, pos, 
            edgelist=edges, 
            edge_color=congestion, 
            edge_cmap=plt.cm.YlOrRd, 
            width=2
        )
        
        plt.colorbar(ec, label='Congestion Ratio (Volume/Capacity)')
        plt.title(f"Urban Traffic Flow Simulation ({self.grid_size[0]}x{self.grid_size[1]} Grid)")
        plt.show()

    def get_optimal_routes(self):
        """
        Identifies roads that are over capacity and suggests them for expansion or rerouting.
        """
        bottlenecks = []
        for u, v, data in self.graph.edges(data=True):
            if data['volume'] > data['capacity']:
                bottlenecks.append((u, v, data['volume'] / data['capacity']))
        
        return sorted(bottlenecks, key=lambda x: x[2], reverse=True)

if __name__ == "__main__":
    # 1. Initialize a 6x6 city grid
    sim = UrbanTrafficSimulator(grid_size=(6, 6))
    
    # 2. Run simulation steps to reach a "User Equilibrium" approximation
    print("Simulating traffic flow...")
    for i in range(5):
        sim.simulate_traffic(num_trips=200)
        print(f"Iteration {i+1} complete.")

    # 3. Identify bottlenecks
    print("\nTop 5 Bottlenecks (Congestion Ratio):")
    bottlenecks = sim.get_optimal_routes()
    for u, v, ratio in bottlenecks[:5]:
        print(f"Road {u} -> {v}: {ratio:.2f}")

    # 4. Visualize the results
    sim.visualize_congestion()