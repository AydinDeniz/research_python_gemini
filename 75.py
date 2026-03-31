import networkx as nx
import matplotlib.pyplot as plt

class SiemensProjectManager:
    def __init__(self):
        self.dag = nx.DiGraph()
        self.tasks = {} # Store metadata like duration

    def add_task(self, task_id, name, duration, dependencies=None):
        self.tasks[task_id] = {'name': name, 'duration': duration}
        self.dag.add_node(task_id, name=name, duration=duration)
        
        if dependencies:
            for dep in dependencies:
                self.dag.add_edge(dep, task_id)
        
        # Check for cycles immediately
        if not nx.is_directed_acyclic_graph(self.dag):
            self.dag.remove_node(task_id)
            del self.tasks[task_id]
            raise ValueError(f"⚠️ Adding task '{name}' would create a circular dependency!")

    def get_execution_order(self):
        # Topological sort gives a valid linear sequence
        return list(nx.topological_sort(self.dag))

    def calculate_critical_path(self):
        # We use the longest path in a DAG where weights are durations
        # This identifies the bottleneck sequence
        for u, v in self.dag.edges():
            self.dag[u][v]['weight'] = self.tasks[u]['duration']
            
        critical_path = nx.dag_longest_path(self.dag, weight='weight')
        total_duration = sum(self.tasks[node]['duration'] for node in critical_path)
        return critical_path, total_duration

    def visualize(self):
        plt.figure(figsize=(10, 6))
        pos = nx.spring_layout(self.dag)
        
        # Draw nodes and labels
        nx.draw(self.dag, pos, with_labels=True, node_color='lightblue', 
                node_size=2000, font_size=10, font_weight='bold', arrows=True)
        
        # Highlight Critical Path in Red
        cp, _ = self.calculate_critical_path()
        path_edges = list(zip(cp, cp[1:]))
        nx.draw_networkx_nodes(self.dag, pos, nodelist=cp, node_color='salmon')
        nx.draw_networkx_edges(self.dag, pos, edgelist=path_edges, edge_color='red', width=2)
        
        plt.title("Siemens Project Task Dependency Graph (Red = Critical Path)")
        plt.show()

# --- Example Usage ---
pm = SiemensProjectManager()

try:
    # Adding tasks for a hypothetical Turbine Installation
    pm.add_task("T1", "Site Preparation", duration=5)
    pm.add_task("T2", "Foundation Pouring", duration=10, dependencies=["T1"])
    pm.add_task("T3", "Turbine Delivery", duration=15)
    pm.add_task("T4", "Mechanical Assembly", duration=8, dependencies=["T2", "T3"])
    pm.add_task("T5", "Electrical Wiring", duration=12, dependencies=["T4"])
    pm.add_task("T6", "Final Testing", duration=5, dependencies=["T5"])

    order = pm.get_execution_order()
    cp, total_time = pm.calculate_critical_path()

    print(f"🚀 Recommended Execution Order: {' -> '.join(order)}")
    print(f"🔥 Critical Path: {' -> '.join(cp)}")
    print(f"⏳ Minimum Project Duration: {total_time} days")

    pm.visualize()

except ValueError as e:
    print(e)