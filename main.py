import typer
import ollama
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm
from rich.syntax import Syntax
from rich.markdown import Markdown
import subprocess
import sys
import tempfile
from pathlib import Path

app = typer.Typer()
console = Console()


class TaskWeaver:
    def __init__(self, model: str = "llama3", execution_timeout: int = 30):
        self.model = model
        self.execution_timeout = execution_timeout
        self.console = Console()

    def _validate_generated_code(self, code: str) -> None:
        blocked_patterns = [
            "os.system(",
            "subprocess.Popen(",
            "subprocess.call(",
            "eval(",
            "exec(",
            "__import__(",
        ]
        found = [pattern for pattern in blocked_patterns if pattern in code]
        if found:
            raise ValueError(
                f"Generated code contains blocked patterns: {', '.join(found)}"
            )
        
    def plan(self, task: str) -> str:
        self.console.print("\n[bold cyan] Planning...[/bold cyan]")
        
        prompt = f"""You are a helpful automation assistant. A user wants to perform this task:
"{task}"

Generate a clear, step-by-step plan of what needs to be done. Be specific about:
1. What files/folders will be affected
2. What operations will be performed
3. Any safety considerations

Keep the plan concise (3-5 steps maximum).
"""
        
        try:
            response = ollama.generate(model=self.model, prompt=prompt)
            plan = response['response']
            
            self.console.print(Panel(
                Markdown(plan),
                title=" Execution Plan",
                border_style="cyan"
            ))
            
            return plan
        except Exception as e:
            raise RuntimeError(f"Error during planning: {e}") from e
    
    def code(self, task: str, plan: str) -> str:
        self.console.print("\n[bold yellow]  Generating code...[/bold yellow]")
        
        prompt = f"""You are a Python code generator for automation tasks.

Task: "{task}"

Plan:
{plan}

Generate a complete, safe Python script that accomplishes this task. Follow these rules:
1. Use ONLY standard library and common packages (pathlib, os, shutil, json, csv).
2. Add safety checks (e.g., check if paths exist before operating).
3. Use try-except blocks for error handling.
4. Add comments explaining each major step.
5. DO NOT use dangerous operations like os.system() with user input.
6. Print progress messages using print() statements.
7. The script should be complete and runnable as-is.

Output ONLY the Python code, no explanations. Start directly with imports.
"""
        
        try:
            response = ollama.generate(model=self.model, prompt=prompt)
            code = response['response']

            if "```python" in code:
                code = code.split("```python")[1].split("```")[0].strip()
            elif "```" in code:
                code = code.split("```")[1].split("```")[0].strip()

            self._validate_generated_code(code)

            syntax = Syntax(code, "python", theme="monokai", line_numbers=True)
            self.console.print(Panel(
                syntax,
                title=" Generated Code",
                border_style="yellow"
            ))
            
            return code
        except Exception as e:
            raise RuntimeError(f"Error during code generation: {e}") from e
    
    def execute(self, code: str):
        if not Confirm.ask("\n[bold green]Execute this code?[/bold green]"):
            self.console.print("[yellow]  Execution cancelled by user.[/yellow]")
            return
        
        self.console.print("\n[bold green]  Executing...[/bold green]\n")

        temp_file = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", delete=False, encoding="utf-8"
            ) as handle:
                handle.write(code)
                temp_file = Path(handle.name)

            result = subprocess.run(
                [sys.executable, str(temp_file)],
                capture_output=True,
                text=True,
                timeout=self.execution_timeout
            )

            if result.stdout:
                self.console.print("[bold]Output:[/bold]")
                self.console.print(result.stdout)
            
            if result.returncode == 0:
                self.console.print("\n[bold green] Task completed successfully![/bold green]")
            else:
                self.console.print(f"\n[bold red] Error occurred:[/bold red]\n{result.stderr}")
        except subprocess.TimeoutExpired:
            self.console.print(
                f"[bold red]Execution timed out after {self.execution_timeout} seconds.[/bold red]"
            )
        except Exception as e:
            self.console.print(f"[bold red] Execution error: {e}[/bold red]")

        finally:
            if temp_file and temp_file.exists():
                temp_file.unlink()
    
    def run(self, task: str):
        self.console.print(Panel.fit(
            "[bold cyan]TaskWeaver[/bold cyan] \nLocal Automation Agent",
            border_style="cyan"
        ))
        
        self.console.print(f"\n[bold]Task:[/bold] {task}\n")

        plan = self.plan(task)

        code = self.code(task, plan)

        self.execute(code)


@app.command()
def main(
    task: str = typer.Argument(..., help="The task you want to automate"),
    model: str = typer.Option("llama3", "--model", "-m", help="Ollama model to use"),
    timeout: int = typer.Option(30, "--timeout", "-t", min=1, help="Execution timeout in seconds")
):
    
    agent = TaskWeaver(model=model, execution_timeout=timeout)
    try:
        agent.run(task)
    except RuntimeError as error:
        console.print(f"[bold red]{error}[/bold red]")
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
