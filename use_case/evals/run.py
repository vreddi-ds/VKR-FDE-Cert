import sys

if "--tc4" in sys.argv:
    # Run the standalone historical TC4 quality evaluation.
    from use_case.evals import step6_run

else:
    # Run the integrated TC4 and TC6 regression suite.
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