import sys

if "--tc7-scaling" in sys.argv:

    from use_case.evals import tc7_memory_tests

    tc7_memory_tests.run_scaling()
elif "--tc7-truthfulness" in sys.argv:
    from use_case.evals import tc7_memory_tests
    tc7_memory_tests.run_truthfulness()
# elif "--tc7-memory" in sys.argv:
#     from use_case.evals import tc7_memory_tests

#     tc7_memory_tests.run_staleness()
#     tc7_memory_tests.run_cost_saving()
elif "--tc7-memory" in sys.argv:
    from use_case.evals import tc7_memory_tests

    tc7_memory_tests.run_all_memory_tests()
elif "--tc7" in sys.argv:
    from use_case.evals import tc7_run

elif "--tc4" in sys.argv:
    from use_case.evals import step6_run

else:
    from use_case.evals import tc6_run



# if "--tc6" in sys.argv:
#     from use_case.evals import tc6_run

# elif "--tc4" in sys.argv:
#     from use_case.evals import step6_run

# else:
#     print("\n=== Week 4: Quality Evaluation ===")
#     from use_case.evals import step6_run

#     print("\n=== Week 6: Security Evaluation ===")
#     from use_case.evals import tc6_run