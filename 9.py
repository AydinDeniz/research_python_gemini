import numpy as np
import random
import matplotlib.pyplot as plt

class GeneticAlgorithmTSP:
    def __init__(self, cities, pop_size=100, elite_size=20, mutation_rate=0.01, generations=500):
        self.cities = cities
        self.pop_size = pop_size
        self.elite_size = elite_size
        self.mutation_rate = mutation_rate
        self.generations = generations
        self.n_cities = len(cities)

    def calculate_distance(self, city1, city2):
        return np.sqrt(np.sum((city1 - city2)**2))

    def route_distance(self, route):
        path_distance = 0
        for i in range(len(route)):
            from_city = self.cities[route[i]]
            to_city = self.cities[route[(i + 1) % self.n_cities]]
            path_distance += self.calculate_distance(from_city, to_city)
        return path_distance

    def initial_population(self):
        population = []
        for _ in range(self.pop_size):
            population.append(random.sample(range(self.n_cities), self.n_cities))
        return population

    def rank_routes(self, population):
        fitness_results = {}
        for i in range(len(population)):
            # Fitness is 1/distance because we want to maximize fitness
            fitness_results[i] = 1 / float(self.route_distance(population[i]))
        return sorted(fitness_results.items(), key=lambda x: x[1], reverse=True)

    def selection(self, pop_ranked):
        selection_results = []
        # Elitism: carry over the best performers
        for i in range(self.elite_size):
            selection_results.append(pop_ranked[i][0])
        
        # Roulette Wheel Selection for the rest
        df = np.array([x[1] for x in pop_ranked])
        probabilities = df / df.sum()
        for _ in range(len(pop_ranked) - self.elite_size):
            pick = np.random.choice(len(pop_ranked), p=probabilities)
            selection_results.append(pick)
        return selection_results

    def crossover(self, parent1, parent2):
        # Ordered Crossover (OX) to maintain valid permutations
        child = [-1] * self.n_cities
        start, end = sorted(random.sample(range(self.n_cities), 2))
        
        child[start:end] = parent1[start:end]
        
        pointer = 0
        for city in parent2:
            if city not in child:
                while child[pointer] != -1:
                    pointer += 1
                child[pointer] = city
        return child

    def mutate(self, individual):
        # Swap Mutation
        for i in range(self.n_cities):
            if random.random() < self.mutation_rate:
                swap_with = random.randint(0, self.n_cities - 1)
                individual[i], individual[swap_with] = individual[swap_with], individual[i]
        return individual

    def run(self):
        pop = self.initial_population()
        progress = []
        
        print(f"[System] Starting GA for {self.n_cities} cities...")

        for i in range(self.generations):
            pop_ranked = self.rank_routes(pop)
            progress.append(1 / pop_ranked[0][1])
            
            selected_indices = self.selection(pop_ranked)
            mating_pool = [pop[idx] for idx in selected_indices]
            
            # Create next generation
            next_gen = mating_pool[:self.elite_size] # Carry over elites
            for j in range(len(mating_pool) - self.elite_size):
                child = self.crossover(mating_pool[j], mating_pool[len(mating_pool) - j - 1])
                next_gen.append(self.mutate(child))
            
            pop = next_gen
            
            if i % 100 == 0:
                print(f"Generation {i}: Best Distance = {progress[-1]:.2f}")

        best_route_idx = self.rank_routes(pop)[0][0]
        best_route = pop[best_route_idx]
        return best_route, progress

# --- Execution and Visualization ---

# 1. Generate random cities (simulating Siemens factory locations)
np.random.seed(42)
num_cities = 25
city_coords = np.random.rand(num_cities, 2) * 100

# 2. Run GA
ga = GeneticAlgorithmTSP(city_coords, pop_size=100, elite_size=20, mutation_rate=0.01, generations=500)
best_route, history = ga.run()

# 3. Plotting
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 5))

# Plot Convergence
ax1.plot(history, color='blue')
ax1.set_title("Convergence Curve")
ax1.set_xlabel("Generation")
ax1.set_ylabel("Total Distance")
ax1.grid(True)

# Plot Final Route
x = [city_coords[i][0] for i in best_route] + [city_coords[best_route[0]][0]]
y = [city_coords[i][1] for i in best_route] + [city_coords[best_route[0]][1]]
ax2.plot(x, y, 'o-', mfc='red', color='black')
ax2.set_title(f"Optimized Route (Dist: {history[-1]:.2f})")
for i, txt in enumerate(range(num_cities)):
    ax2.annotate(txt, (city_coords[i][0], city_coords[i][1]))

plt.tight_layout()
plt.show()