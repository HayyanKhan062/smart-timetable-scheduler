# Concept Map: Lab Manual to Project

Group: Muhammad Hayyan Khan (SP25-BCS-062) and Muhammad Awais (SP25-BCS-110).
Instructor: Rasool Bukhsh.

Manual: AIC262 Introduction to AI Lab Manual. Only lab manual concepts are used,
on the real department timetable. No concept outside the manual is claimed. Run `python3 main.py --demo`.
Lab 08 is the midterm and Lab 16 is the final exam, so they have no
concept to implement.

| Lab | Manual concept | Where used in project | File | Demo |
|---|---|---|---|---|
| Lab 01 | Python basics: conditionals, loops, functions, classes | Whole project is pure Python, standard library only | all files, `main.py` | Step 1 |
| Lab 02 | Data structures: lists, tuples, sets, dicts; memory usage, tracemalloc profiling | Courses and sessions in lists, slots as (day, period, room) tuples, teachers and sections in sets, indexes in dicts; dataset memory measured with sys.getsizeof and tracemalloc | `data_memory.py`, `memory_report` | Step 1 |
| Lab 03 | Depth First Search | Relocating one session to a target slot, LIFO stack | `search_algorithms.py`, `depth_first_search` | Step 6 |
| Lab 04 | Breadth First Search and Uniform Cost Search | Same relocation problem; BFS least moves, UCS cheapest disruption path with priority queue on g(n) | `search_algorithms.py`, `breadth_first_search`, `uniform_cost_search` | Step 6 |
| Lab 05 | Greedy Best-First Search | Priority is h(n) only, compared with the other searches | `search_algorithms.py`, `greedy_best_first_search` | Step 6 |
| Lab 06 | A* Search, f(n) = g(n) + h(n), Manhattan and Euclidean heuristics | Optimal relocation path, both heuristics admissible, benchmark of nodes, cost and time | `search_algorithms.py`, `a_star_search`, `h_manhattan`, `h_euclidean` | Step 6 |
| Lab 07 | Hill Climbing, Simulated Annealing | Improving timetable fitness with clash-free moves, 1,200 iterations each, compared | `local_search.py` | Step 5 |
| Lab 09 | Genetic Algorithms: selection, crossover, mutation, elitism, fitness | Tournament selection, section-block crossover with clash repair, mutation, elitism | `genetic_optimizer.py`, `evolve` | Step 4 |
| Lab 10 | Minimax and Alpha-Beta Pruning | Disruption minimises, department repair maximises, depth 3; plain and pruned node counts compared | `minimax.py` | Step 11 |
| Lab 11 | CSP: variables, domains, constraints, backtracking, MRV, degree heuristic, LCV, forward checking, AC-3 | 704 sessions as variables, (day, period, room) domains; full solve plus AC-3 and ordering comparison on BCS-4B subset | `csp_solver.py`, `arc_consistency.py` | Steps 2, 3 |
| Lab 12 | Cloud-Based Python with Google Colab | Colab notebook uploads the zip and runs the same demo; local run needs no installation | `AI_Lab_Project_Colab.ipynb` | Notebook |
| Lab 13 | Supervised ML Classification | Perceptron classifier predicts improving moves from labelled sampled moves; train/test split, accuracy, confusion matrix, precision, recall | `perceptron.py` | Step 8 |
| Lab 14 | Supervised ML Regression | Linear regression by gradient descent predicts fitness change of a move; MSE, MAE, R2 on held-out data; ranks fresh moves | `regression.py` | Step 9 |
| Lab 15 | Knowledge Representation and Reasoning, graph databases | Timetable as knowledge graph: teacher, section, course, session, room, slot nodes with teaches, attends, uses_room, at_slot edges; graph queries, shortest path, free-room reasoning. Local pure-Python graph, same idea as Neo4j property graph and Cypher, no server needed | `graph_database.py` | Step 10 |
| Lab 15 | Knowledge representation: rules, forward and backward chaining (part of Lab 15 reasoning) | Rules derive prerequisites and feasible slots; backward chaining proves slot queries with trace | `rules_engine.py`, `knowledge_base.py` | Steps 1, 7 |
