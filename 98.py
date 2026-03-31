import os
import hashlib
import git
import networkx as nx
import matplotlib.pyplot as plt
from collections import defaultdict

class CodeDuplicateTracker:
    def __init__(self, repo_paths, chunk_size=5):
        self.repo_paths = repo_paths
        self.chunk_size = chunk_size
        self.fragment_map = defaultdict(set)
        self.repo_names = [os.path.basename(p.rstrip('/')) for p in repo_paths]

    def _get_file_fragments(self, file_path):
        fragments = []
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                lines = [line.strip() for line in f.readlines() if line.strip()]
                for i in range(len(lines) - self.chunk_size + 1):
                    chunk = "".join(lines[i:i + self.chunk_size])
                    chunk_hash = hashlib.md5(chunk.encode('utf-8')).hexdigest()
                    fragments.append(chunk_hash)
        except Exception:
            pass
        return fragments

    def scan_repositories(self):
        for path in self.repo_paths:
            repo_name = os.path.basename(path.rstrip('/'))
            if not os.path.exists(path):
                continue
            
            for root, _, files in os.walk(path):
                if '.git' in root:
                    continue
                for file in files:
                    if file.endswith('.py'):
                        file_path = os.path.join(root, file)
                        hashes = self._get_file_fragments(file_path)
                        for h in hashes:
                            self.fragment_map[h].add(repo_name)

    def generate_graph(self):
        G = nx.Graph()
        G.add_nodes_from(self.repo_names)
        
        edge_weights = defaultdict(int)
        
        for repos in self.fragment_map.values():
            if len(repos) > 1:
                repo_list = sorted(list(repos))
                for i in range(len(repo_list)):
                    for j in range(i + 1, len(repo_list)):
                        edge_weights[(repo_list[i], repo_list[j])] += 1
        
        for (u, v), weight in edge_weights.items():
            G.add_edge(u, v, weight=weight)
            
        return G

    def visualize(self, G):
        plt.figure(figsize=(10, 8))
        pos = nx.spring_layout(G, k=0.5)
        weights = [G[u][v]['weight'] for u, v in G.edges()]
        
        if weights:
            max_w = max(weights)
            normalized_weights = [ (w / max_w) * 5 for w in weights]
        else:
            normalized_weights = 1

        nx.draw(G, pos, with_labels=True, node_color='skyblue', 
                node_size=2000, edge_color='gray', width=normalized_weights,
                font_size=10, font_weight='bold')
        
        edge_labels = nx.get_edge_attributes(G, 'weight')
        nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels)
        
        plt.title("Cross-Repository Code Duplication Dependency Graph")
        plt.show()

if __name__ == "__main__":
    # Example usage with local paths
    paths = [
        "/path/to/repo1",
        "/path/to/repo2",
        "/path/to/repo3"
    ]
    
    tracker = CodeDuplicateTracker(paths)
    tracker.scan_repositories()
    graph = tracker.generate_graph()
    tracker.visualize(graph)