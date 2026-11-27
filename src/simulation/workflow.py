"""LangGraph execution topology; the graph never performs provider calls."""
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime


class WorkflowState(TypedDict):
    trace: list[str]


class WorkflowContext(TypedDict):
    simulation: Any


def stage(label, method):
    def execute(state: WorkflowState, runtime: Runtime[WorkflowContext]):
        getattr(runtime.context['simulation'], method)()
        return {'trace': [*state['trace'], label]}
    return execute


def split_route(state: WorkflowState, runtime: Runtime[WorkflowContext]):
    return 'split_sale' if runtime.context['simulation'].config.cash_deadline is not None else 'finish'


def compile_workflow():
    graph = StateGraph(WorkflowState, context_schema=WorkflowContext)
    previous = START
    for label, method in (('farmer', '_run_farmer'), ('market', '_run_market'),
                          ('logistics', '_run_logistics'), ('evaluate', '_run_negotiation'),
                          ('recommend', '_finish_recommendation')):
        graph.add_node(label, stage(label, method))
        graph.add_edge(previous, label)
        previous = label
    graph.add_node('split_sale', stage('split_sale', '_run_split'))
    graph.add_conditional_edges(previous, split_route, {'split_sale': 'split_sale', 'finish': END})
    graph.add_edge('split_sale', END)
    return graph.compile()


WORKFLOW = compile_workflow()
