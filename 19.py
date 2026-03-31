import tkinter as tk
from tkinter import simpledialog, messagebox
import collections
import heapq
import math

class GraphVisualizer:
    def __init__(self, master):
        self.master = master
        master.title("Graph Algorithm Visualizer")

        # Graph data structures
        # self.nodes: {node_id: {'x': x, 'y': y, 'canvas_id': oval_id, 'text_id': text_id, 'neighbors': {neighbor_id: edge_canvas_id, ...}}}
        self.nodes = {}  
        # self.edges: {edge_canvas_id: {'from': node1_id, 'to': node2_id, 'weight': weight, 'line_id': line_id, 'text_id': weight_text_id}}
        self.edges = {}  
        self.next_node_id = 0 # Counter for unique node IDs

        # State for interactive edge drawing
        self.selected_node_for_edge = None
        self.temp_line_id = None

        # Algorithm visualization state
        self.algorithm_running = False
        self.algorithm_steps = [] # Stores sequence of actions for step-by-step visualization
        self.current_step_index = 0
        self.current_algorithm_type = None
        self.visited_nodes = set() # Nodes marked as visited during algorithm execution
        self.visited_edges = set() # Edges marked as explored during algorithm execution
        self.path_edges = set()    # Edges forming the final path (e.g., Dijkstra)

        self.setup_ui()

    def setup_ui(self):
        """Sets up the Tkinter GUI elements."""
        # Canvas for drawing the graph
        self.canvas = tk.Canvas(self.master, width=800, height=600, bg="white", bd=2, relief="groove")
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Control panel on the right
        self.control_frame = tk.Frame(self.master, width=200, bg="#f0f0f0")
        self.control_frame.pack(side=tk.RIGHT, fill=tk.Y)

        tk.Label(self.control_frame, text="Graph Controls", font=("Arial", 12, "bold"), bg="#f0f0f0").pack(pady=10)

        self.add_node_button = tk.Button(self.control_frame, text="Add Node (Left-Click Canvas)", command=self.set_mode_add_node)
        self.add_node_button.pack(pady=5, padx=10, fill=tk.X)

        self.add_edge_button = tk.Button(self.control_frame, text="Add Edge (Right-Click+Drag)", command=self.set_mode_add_edge)
        self.add_edge_button.pack(pady=5, padx=10, fill=tk.X)
        
        tk.Button(self.control_frame, text="Clear Graph", command=self.clear_graph).pack(pady=5, padx=10, fill=tk.X)

        tk.Label(self.control_frame, text="Algorithm Controls", font=("Arial", 12, "bold"), bg="#f0f0f0").pack(pady=10)

        # Entry for start node ID
        self.start_node_entry = tk.Entry(self.control_frame, width=10)
        self.start_node_entry.pack(pady=2)
        self.start_node_entry.insert(0, "Start Node ID")
        self.start_node_entry.bind("<FocusIn>", lambda event: self.start_node_entry.delete(0, tk.END) if self.start_node_entry.get() == "Start Node ID" else None)
        self.start_node_entry.bind("<FocusOut>", lambda event: self.start_node_entry.insert(0, "Start Node ID") if not self.start_node_entry.get() else None)

        # Entry for end node ID (primarily for Dijkstra)
        self.end_node_entry = tk.Entry(self.control_frame, width=10)
        self.end_node_entry.pack(pady=2)
        self.end_node_entry.insert(0, "End Node ID (Dijkstra)")
        self.end_node_entry.bind("<FocusIn>", lambda event: self.end_node_entry.delete(0, tk.END) if self.end_node_entry.get() == "End Node ID (Dijkstra)" else None)
        self.end_node_entry.bind("<FocusOut>", lambda event: self.end_node_entry.insert(0, "End Node ID (Dijkstra)") if not self.end_node_entry.get() else None)

        # Algorithm execution buttons
        tk.Button(self.control_frame, text="Run BFS", command=self.run_bfs).pack(pady=5, padx=10, fill=tk.X)
        tk.Button(self.control_frame, text="Run DFS", command=self.run_dfs).pack(pady=5, padx=10, fill=tk.X)
        tk.Button(self.control_frame, text="Run Dijkstra", command=self.run_dijkstra).pack(pady=5, padx=10, fill=tk.X)
        
        # Step-by-step control for BFS/DFS
        self.next_step_button = tk.Button(self.control_frame, text="Next Step", command=self.next_step, state=tk.DISABLED)
        self.next_step_button.pack(pady=10, padx=10, fill=tk.X)
        
        self.reset_algo_button = tk.Button(self.control_frame, text="Reset Algorithm", command=self.reset_algorithm_state, state=tk.DISABLED)
        self.reset_algo_button.pack(pady=5, padx=10, fill=tk.X)

        # Status display
        self.status_label = tk.Label(self.control_frame, text="Ready", bg="#f0f0f0", wraplength=180, justify=tk.LEFT)
        self.status_label.pack(pady=10, padx=5, fill=tk.X)
        
        # Canvas event bindings for interactive drawing
        self.canvas.bind("<Button-1>", self.on_canvas_left_click)  # Left click for adding nodes
        self.canvas.bind("<Button-3>", self.on_canvas_right_click) # Right click for starting edge
        self.canvas.bind("<B3-Motion>", self.on_canvas_right_drag) # Right drag for drawing temp edge
        self.canvas.bind("<ButtonRelease-3>", self.on_canvas_right_release) # Right release for finishing edge

        self.current_mode = "add_node" # Default interaction mode
        self.set_mode_add_node() # Initialize cursor and status

    def set_mode_add_node(self):
        """Sets the canvas interaction mode to add nodes."""
        self.current_mode = "add_node"
        self.status_label.config(text="Mode: Add Node. Left-click canvas to place nodes.")
        self.canvas.config(cursor="plus")

    def set_mode_add_edge(self):
        """Sets the canvas interaction mode to add edges."""
        self.current_mode = "add_edge"
        self.status_label.config(text="Mode: Add Edge. Right-click+drag from one node to another.")
        self.canvas.config(cursor="cross")

    def on_canvas_left_click(self, event):
        """Handles left-click events on the canvas to add nodes."""
        if self.current_mode == "add_node":
            self.add_node(event.x, event.y)
        else:
            self.status_label.config(text="Switch to 'Add Node' mode to add nodes.")

    def on_canvas_right_click(self, event):
        """Handles right-click events on the canvas to start drawing an edge."""
        if self.current_mode == "add_edge":
            item = self.canvas.find_closest(event.x, event.y)
            tags = self.canvas.gettags(item)
            node_id = None
            for tag in tags:
                if tag.startswith("node_"):
                    node_id = int(tag.split("_")[1])
                    break
            
            if node_id is not None and node_id in self.nodes:
                self.selected_node_for_edge = node_id
                x, y = self.nodes[node_id]['x'], self.nodes[node_id]['y']
                # Draw a temporary dashed line to indicate edge drawing
                self.temp_line_id = self.canvas.create_line(x, y, event.x, event.y, fill="gray", dash=(4, 2), width=2)
                self.status_label.config(text=f"Drawing edge from Node {node_id}...")
            else:
                self.status_label.config(text="Right-click+drag must start from an existing node.")

    def on_canvas_right_drag(self, event):
        """Updates the temporary edge line as the user drags."""
        if self.current_mode == "add_edge" and self.selected_node_for_edge is not None and self.temp_line_id is not None:
            x, y = self.nodes[self.selected_node_for_edge]['x'], self.nodes[self.selected_node_for_edge]['y']
            self.canvas.coords(self.temp_line_id, x, y, event.x, event.y)

    def on_canvas_right_release(self, event):
        """Finalizes edge creation on right-click release."""
        if self.current_mode == "add_edge" and self.selected_node_for_edge is not None:
            if self.temp_line_id:
                self.canvas.delete(self.temp_line_id) # Remove temporary line
                self.temp_line_id = None

            item = self.canvas.find_closest(event.x, event.y)
            tags = self.canvas.gettags(item)
            target_node_id = None
            for tag in tags:
                if tag.startswith("node_"):
                    target_node_id = int(tag.split("_")[1])
                    break
            
            if target_node_id is not None and target_node_id != self.selected_node_for_edge and target_node_id in self.nodes:
                self.add_edge(self.selected_node_for_edge, target_node_id)
            else:
                self.status_label.config(text="Edge drawing cancelled or invalid target. Release on another node.")
            
            self.selected_node_for_edge = None # Reset selection
            self.status_label.config(text="Mode: Add Edge. Right-click+drag from one node to another.")

    def add_node(self, x, y):
        """Adds a new node to the graph and canvas."""
        node_id = self.next_node_id
        self.next_node_id += 1

        node_radius = 20
        # Draw the node (oval)
        canvas_id = self.canvas.create_oval(x - node_radius, y - node_radius,
                                            x + node_radius, y + node_radius,
                                            fill="lightblue", outline="blue", width=2,
                                            tags=(f"node_{node_id}", "node"))
        # Draw the node ID text
        text_id = self.canvas.create_text(x, y, text=str(node_id), font=("Arial", 10, "bold"),
                                          tags=(f"node_{node_id}_text", "node_text"))

        self.nodes[node_id] = {'x': x, 'y': y, 'canvas_id': canvas_id, 'text_id': text_id, 'neighbors': {}}
        self.status_label.config(text=f"Added Node {node_id} at ({x}, {y})")

    def add_edge(self, node1_id, node2_id):
        """Adds a new edge between two nodes to the graph and canvas."""
        if node1_id not in self.nodes or node2_id not in self.nodes:
            messagebox.showerror("Error", "One or both nodes for the edge do not exist.")
            return
        
        # Check if edge already exists (undirected graph)
        if node2_id in self.nodes[node1_id]['neighbors'] or node1_id in self.nodes[node2_id]['neighbors']:
            messagebox.showinfo("Info", f"Edge already exists between Node {node1_id} and Node {node2_id}.")
            return

        # Prompt for edge weight
        weight = simpledialog.askfloat("Edge Weight", f"Enter weight for edge {node1_id}-{node2_id}:", initialvalue=1.0)
        if weight is None: # User cancelled input
            return
        if weight <= 0:
            messagebox.showerror("Error", "Edge weight must be positive.")
            return
        
        x1, y1 = self.nodes[node1_id]['x'], self.nodes[node1_id]['y']
        x2, y2 = self.nodes[node2_id]['x'], self.nodes[node2_id]['y']

        line_id = self.canvas.create_line(x1, y1, x2, y2, fill="black", width=2, tags=("edge"))
        
        # Calculate midpoint for weight text
        mid_x, mid_y = (x1 + x2) / 2, (y1 + y2) / 2
        text_id = self.canvas.create_text(mid_x, mid_y, text=str(weight), fill="darkblue", font=("Arial", 8), tags=("edge_weight"))

        # Store edge information
        self.edges[line_id] = {'from': node1_id, 'to': node2_id, 'weight': weight, 'line_id': line_id, 'text_id': text_id}
        
        # Add to neighbors for both nodes (undirected graph)
        self.nodes[node1_id]['neighbors'][node2_id] = line_id
        self.nodes[node2_id]['neighbors'][node1_id] = line_id

        # Send edge lines and text to the back so nodes are always visible on top
        self.canvas.tag_lower(line_id)
        self.canvas.tag_lower(text_id)

        self.status_label.config(text=f"Added Edge {node1_id}-{node2_id} with weight {weight}")

    def clear_graph(self):
        """Clears all nodes, edges, and algorithm state from the canvas and data structures."""
        self.canvas.delete("all")
        self.nodes.clear()
        self.edges.clear()
        self.next_node_id = 0
        self.selected_node_for_edge = None
        self.temp_line_id = None
        self.reset_algorithm_state() # Also resets colors
        self.status_label.config(text="Graph cleared. Ready to add nodes.")

    def reset_algorithm_state(self):
        """Resets the state of the algorithm visualization and restores default graph colors."""
        self.algorithm_running = False
        self.algorithm_steps = []
        self.current_step_index = 0
        self.current_algorithm_type = None
        self.visited_nodes.clear()
        self.visited_edges.clear()
        self.path_edges.clear()
        
        # Reset node colors
        for node_id, data in self.nodes.items():
            self.canvas.itemconfig(data['canvas_id'], fill="lightblue", outline="blue")
        # Reset edge colors and width
        for edge_id, data in self.edges.items():
            self.canvas.itemconfig(data['line_id'], fill="black", width=2)
            self.canvas.itemconfig(data['text_id'], fill="darkblue")

        self.next_step_button.config(state=tk.DISABLED)
        self.reset_algo_button.config(state=tk.DISABLED)
        self.status_label.config(text="Algorithm state reset. Ready.")

    def get_start_node_id(self):
        """Retrieves and validates the start node ID from the entry field."""
        try:
            start_node_id = int(self.start_node_entry.get())
            if start_node_id not in self.nodes:
                messagebox.showerror("Error", f"Start Node {start_node_id} does not exist.")
                return None
            return start_node_id
        except ValueError:
            messagebox.showerror("Error", "Please enter a valid integer for the start node ID.")
            return None

    def get_end_node_id(self):
        """Retrieves and validates the end node ID from the entry field."""
        try:
            end_node_id = int(self.end_node_entry.get())
            if end_node_id not in self.nodes:
                messagebox.showerror("Error", f"End Node {end_node_id} does not exist.")
                return None
            return end_node_id
        except ValueError:
            # If the field is default text or empty, it's fine for BFS/DFS (where end node is optional)
            if self.end_node_entry.get() in ["End Node ID (Dijkstra)", ""]:
                return None
            messagebox.showerror("Error", "Please enter a valid integer for the end node ID.")
            return None

    def run_bfs(self):
        """Prepares and runs the Breadth-First Search algorithm."""
        start_node_id = self.get_start_node_id()
        if start_node_id is None:
            return
        
        self.reset_algorithm_state()
        self.current_algorithm_type = "BFS"
        self.status_label.config(text=f"Running BFS from Node {start_node_id}...")
        
        queue = collections.deque([start_node_id])
        self.visited_nodes.add(start_node_id)
        
        self.algorithm_steps.append({'type': 'visit_node', 'node': start_node_id, 'info': f"Start BFS at Node {start_node_id}"})

        while queue:
            current_node = queue.popleft()
            
            # Sort neighbors for consistent visualization (optional)
            sorted_neighbors = sorted(self.nodes[current_node]['neighbors'].items(), key=lambda item: item[0])

            for neighbor_id, edge_id in sorted_neighbors:
                if neighbor_id not in self.visited_nodes:
                    self.visited_nodes.add(neighbor_id)
                    queue.append(neighbor_id)
                    self.algorithm_steps.append({'type': 'explore_edge', 'edge': edge_id, 'info': f"Explore edge {current_node}-{neighbor_id}"})
                    self.algorithm_steps.append({'type': 'visit_node', 'node': neighbor_id, 'info': f"Visit Node {neighbor_id}"})
        
        self.algorithm_steps.append({'type': 'finished', 'info': "BFS finished."})
        self.algorithm_running = True
        self.next_step_button.config(state=tk.NORMAL)
        self.reset_algo_button.config(state=tk.NORMAL)
        self.next_step() # Show the first step immediately

    def run_dfs(self):
        """Prepares and runs the Depth-First Search algorithm."""
        start_node_id = self.get_start_node_id()
        if start_node_id is None:
            return
        
        self.reset_algorithm_state()
        self.current_algorithm_type = "DFS"
        self.status_label.config(text=f"Running DFS from Node {start_node_id}...")

        stack = [start_node_id]
        self.visited_nodes.add(start_node_id)

        self.algorithm_steps.append({'type': 'visit_node', 'node': start_node_id, 'info': f"Start DFS at Node {start_node_id}"})

        while stack:
            current_node = stack[-1] # Peek at the top of the stack
            
            found_unvisited_neighbor = False
            # Sort neighbors for consistent visualization (optional)
            sorted_neighbors = sorted(self.nodes[current_node]['neighbors'].items(), key=lambda item: item[0])

            for neighbor_id, edge_id in sorted_neighbors:
                if neighbor_id not in self.visited_nodes:
                    self.visited_nodes.add(neighbor_id)
                    stack.append(neighbor_id)
                    self.algorithm_steps.append({'type': 'explore_edge', 'edge': edge_id, 'info': f"Explore edge {current_node}-{neighbor_id}"})
                    self.algorithm_steps.append({'type': 'visit_node', 'node': neighbor_id, 'info': f"Visit Node {neighbor_id}"})
                    found_unvisited_neighbor = True
                    break # Go deeper with this neighbor
            
            if not found_unvisited_neighbor:
                popped_node = stack.pop() # Backtrack if no unvisited neighbors
                if stack: # If stack is not empty, indicate backtracking
                    self.algorithm_steps.append({'type': 'backtrack', 'node': popped_node, 'info': f"Backtrack from Node {popped_node}"})
        
        self.algorithm_steps.append({'type': 'finished', 'info': "DFS finished."})
        self.algorithm_running = True
        self.next_step_button.config(state=tk.NORMAL)
        self.reset_algo_button.config(state=tk.NORMAL)
        self.next_step() # Show the first step immediately

    def run_dijkstra(self):
        """Runs Dijkstra's algorithm and visualizes the shortest path."""
        start_node_id = self.get_start_node_id()
        end_node_id = self.get_end_node_id()
        if start_node_id is None or end_node_id is None:
            messagebox.showerror("Error", "Both start and end node IDs are required for Dijkstra's algorithm.")
            return
        if start_node_id == end_node_id:
            messagebox.showinfo("Dijkstra", "Start and end nodes are the same. Shortest distance is 0.")
            return

        self.reset_algorithm_state()
        self.current_algorithm_type = "Dijkstra"
        self.status_label.config(text=f"Running Dijkstra from Node {start_node_id} to Node {end_node_id}...")

        distances = {node_id: float('inf') for node_id in self.nodes}
        distances[start_node_id] = 0
        previous_nodes = {node_id: None for node_id in self.nodes} # To reconstruct the path
        
        # Priority queue stores (distance, node_id)
        priority_queue = [(0, start_node_id)] 

        while priority_queue:
            current_distance, current_node = heapq.heappop(priority_queue)

            # If we've already found a shorter path to this node, skip
            if current_distance > distances[current_node]:
                continue 

            # Optimization: If we reached the end node, we can stop
            if current_node == end_node_id:
                break 

            for neighbor_id, edge_canvas_id in self.nodes[current_node]['neighbors'].items():
                weight = self.edges[edge_canvas_id]['weight']
                distance = current_distance + weight

                # If a shorter path to neighbor is found
                if distance < distances[neighbor_id]:
                    distances[neighbor_id] = distance
                    previous_nodes[neighbor_id] = current_node
                    heapq.heappush(priority_queue, (distance, neighbor_id))
        
        # --- Visualize the shortest path ---
        path = []
        current = end_node_id
        # Reconstruct path by backtracking from end_node_id to start_node_id
        while previous_nodes[current] is not None:
            prev = previous_nodes[current]
            path.insert(0, (prev, current)) # Insert at beginning to get correct order
            current = prev
        
        if path and path[0][0] == start_node_id: # Check if a path from start to end was found
            total_distance = distances[end_node_id]
            self.status_label.config(text=f"Dijkstra: Shortest path from {start_node_id} to {end_node_id} is {total_distance:.2f}")
            
            # Highlight path edges and nodes
            for u, v in path:
                edge_id = self.nodes[u]['neighbors'][v]
                self.path_edges.add(edge_id)
                self.canvas.itemconfig(edge_id, fill="green", width=3) # Path edges are green
                self.canvas.itemconfig(self.edges[edge_id]['text_id'], fill="green")

                # Highlight nodes in the path
                self.canvas.itemconfig(self.nodes[u]['canvas_id'], fill="lightgreen", outline="darkgreen")
                self.canvas.itemconfig(self.nodes[v]['canvas_id'], fill="lightgreen", outline="darkgreen")
            
            # Special highlights for start and end nodes
            self.canvas.itemconfig(self.nodes[start_node_id]['canvas_id'], fill="yellow", outline="orange", width=3)
            self.canvas.itemconfig(self.nodes[end_node_id]['canvas_id'], fill="red", outline="darkred", width=3)

        else:
            self.status_label.config(text=f"Dijkstra: No path found from {start_node_id} to {end_node_id}.")
            messagebox.showinfo("Dijkstra", f"No path found from Node {start_node_id} to Node {end_node_id}.")
        
        # Dijkstra's is not step-by-step in this visualization, so disable 'Next Step'
        self.next_step_button.config(state=tk.DISABLED) 
        self.reset_algo_button.config(state=tk.NORMAL)


    def next_step(self):
        """Executes the next step in the BFS/DFS visualization."""
        if not self.algorithm_running:
            return

        if self.current_step_index < len(self.algorithm_steps):
            step = self.algorithm_steps[self.current_step_index]
            self.status_label.config(text=f"Step {self.current_step_index + 1}: {step['info']}")

            if step['type'] == 'visit_node':
                node_id = step['node']
                self.canvas.itemconfig(self.nodes[node_id]['canvas_id'], fill="lightgreen", outline="darkgreen", width=3)
            elif step['type'] == 'explore_edge':
                edge_id = step['edge']
                self.canvas.itemconfig(edge_id, fill="orange", width=3)
                self.canvas.itemconfig(self.edges[edge_id]['text_id'], fill="orange")
                self.visited_edges.add(edge_id)
            elif step['type'] == 'backtrack':
                node_id = step['node']
                # Optionally change color back or just log the backtracking
                self.canvas.itemconfig(self.nodes[node_id]['canvas_id'], fill="lightgray", outline="gray", width=2)
            elif step['type'] == 'finished':
                self.status_label.config(text=f"{self.current_algorithm_type} finished. Click 'Reset Algorithm' to clear highlights.")
                self.next_step_button.config(state=tk.DISABLED)
                self.algorithm_running = False

            self.current_step_index += 1
        else:
            self.status_label.config(text=f"{self.current_algorithm_type} finished. Click 'Reset Algorithm' to clear highlights.")
            self.next_step_button.config(state=tk.DISABLED)
            self.algorithm_running = False


if __name__ == "__main__":
    root = tk.Tk()
    app = GraphVisualizer(root)
    root.mainloop()