"""Brook: a small scripting language compiled to bytecode for a stack VM.

    from brook.driver import run_source
    run_source('print("hi");')   # -> ['hi']

The pipeline is lexer -> parser -> resolver -> folder -> compiler -> vm.
"""

__version__ = "0.9.3"
