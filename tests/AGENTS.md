# `tests` Package: Technical Documentation

This document provides a detailed technical explanation of the testing structure and conventions within the Nomad project, intended for LLM agent understanding.

## 1. Overview

The `tests` directory, located at the root of the project, contains all the automated tests for the Nomad agent system. The primary testing framework used is `pytest`. The tests aim to ensure the reliability and correctness of individual components (unit tests) and their interactions (integration tests).

## 2. Directory Structure

The `tests` directory generally mirrors the structure of the `nomad` package to maintain clarity and ease of navigation:

*   **`tests/agents/`**: Contains tests specifically for the classes in `nomad.agents`.
    *   `test_base_agent.py`: Tests the functionalities of the `BaseAgent` class, including session management, logging, tool handling, and conversation mechanics (often using mock objects for games and models).
    *   `test_colossal_cave_agent.py`: Tests the `ColossalCaveAgent`, focusing on its specific initialization, prompt generation, and interaction with the `ColossalCaveGame` and an AI model (again, often mocked).
*   **`tests/games/`**: Contains tests for the classes in `nomad.games`.
    *   `test_colossal_cave.py`: Tests the `ColossalCaveGame` implementation, ensuring correct command processing, state changes, scoring, and save/load functionality.
*   **`tests/models/`**: Contains tests for the classes in `nomad.models`.
    *   `test_openai.py`: Tests the `OpenAIModel` (and its multi-provider capabilities for Anthropic/Gemini). This includes testing API interaction (often mocked for non-API specific tests), tool formatting, token counting, conversation history management, and state persistence.
*   **`conftest.py`**: A special `pytest` file used for defining shared fixtures, hooks, and plugins for the test suite.

## 3. Key Testing Components and Conventions

### 3.1. `pytest` Framework

*   Nomad uses `pytest` for writing and running tests due to its simplicity, powerful features (fixtures, markers, plugins), and extensive ecosystem.
*   Tests are typically written as functions prefixed with `test_` within files also prefixed with `test_`.
*   `pytest`'s assertion introspection provides detailed error messages on failures.

### 3.2. `conftest.py`

*   **File Location**: `tests/conftest.py`
*   **Purpose**:
    *   Provides shared fixtures that can be used by any test in the suite.
    *   Implements `pytest` hooks to customize test collection or execution.
*   **Key Functionality in Nomad's `conftest.py`**:
    *   **`--api-test` Command-Line Option**:
        *   `pytest_addoption(parser)`: Adds a custom command-line option `--api-test` to `pytest`. This option defaults to `False`.
        *   **Purpose**: To control the execution of tests that make actual calls to external LLM APIs. These tests can incur costs and depend on external services being available.
    *   **Conditional Skipping of API Tests**:
        *   `pytest_collection_modifyitems(config, items)`: This hook is called after test collection.
            *   If the `--api-test` option **is not** provided, this function iterates through all collected test items. If an item is marked with the `api_test` marker, it is dynamically marked to be skipped with a reason.
            *   If `--api-test` **is** provided, these tests are not skipped and will run.
    *   **`api_test` Marker Registration**:
        *   `pytest_configure(config)`: Registers `api_test` as a known marker, preventing `pytest` from issuing warnings about unknown markers.
        *   **Usage**: Tests that require actual API interaction (e.g., to verify a specific model's response or tool usage with a live API) should be decorated with `@pytest.mark.api_test`.

### 3.3. Mocking

*   The `unittest.mock` library (or `pytest-mock` plugin which provides the `mocker` fixture) is extensively used.
*   **Purpose**:
    *   To isolate components under test by replacing their dependencies with mock objects. For example, when testing an agent, the game and model might be mocked to control their behavior and responses.
    *   To avoid external API calls in tests not marked as `api_test`.
    *   To assert that methods on dependencies are called with the correct arguments.
*   **Examples**:
    *   Mocking `openai.OpenAI().chat.completions.create` to return predefined responses when testing `OpenAIModel` logic without hitting the actual API.
    *   Mocking `BaseGame` methods when testing `BaseAgent` logic to simulate game interactions.

### 3.4. Fixtures

*   `pytest` fixtures are used to provide a fixed baseline for tests, manage test dependencies, and set up/tear down resources.
*   **Examples**:
    *   Fixtures to create temporary directories for session data testing (`tmp_path` is a built-in `pytest` fixture often used for this).
    *   Fixtures to provide pre-configured instances of agents, models, or games.
    *   Fixtures to provide sample configuration dictionaries.

### 3.5. Test Coverage

*   While not explicitly detailed in the provided file contents, a typical goal would be to achieve high test coverage for all critical components and functionalities. Tools like `pytest-cov` can be used to measure this.

## 4. Running Tests

*   Tests are typically run from the root of the project.
*   **Basic Execution**:
    ```bash
    PYTHONPATH=. pytest tests/
    ```
    (Setting `PYTHONPATH=.` ensures that the `nomad` package can be imported correctly by the tests.)
*   **Running API-Dependent Tests**:
    ```bash
    PYTHONPATH=. pytest --api-test tests/
    ```
*   The `run_tests.sh` script in the root directory might provide a convenient way to run tests, potentially including linting or other checks.

## 5. Guidelines for Writing Tests

*   **Clarity and Readability**: Tests should be easy to understand.
*   **Isolation**: Unit tests should focus on a single unit of functionality.
*   **Repeatability**: Tests should produce the same results every time they are run (unless specifically designed to test randomness, which should then be controlled, e.g., by seeding).
*   **Speed**: Tests, especially unit tests, should be fast to encourage frequent execution. API tests are expected to be slower.
*   **Mock Dependencies**: For unit tests, mock external services and complex dependencies.
*   **Use Markers**: Use `@pytest.mark.api_test` for tests requiring live API calls. Consider other markers for categorizing tests (e.g., `@pytest.mark.slow`). 