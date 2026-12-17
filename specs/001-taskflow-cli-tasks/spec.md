# Feature Specification: TaskFlow Command-Line Task Management

**Feature Branch**: `001-taskflow-cli-tasks`

**Created**: 2026-12-17

**Status**: Draft

**Input**: User description: "Build TaskFlow, a lightweight command-line task management application using Python 3.14.x. Its purpose is to demonstrate the complete Spec-Driven Development workflow using GitHub Spec Kit and Claude Code. Core functionality: create a task with a title and optional description; list all tasks; view one task's details; update a task's title and description; delete a task; change task status between Pending, In Progress and Completed; persist tasks locally in a JSON file; validate input and reject invalid operations; display clear success and error messages. Technical boundaries: command-line only; standard library where practical; JSON file persistence; task models, business logic, storage and CLI interaction kept separate; automated tests with pytest; follow the TaskFlow constitution; target Python 3.14.x and verify dependency compatibility. Out of scope: web frontend and REST APIs, authentication and authorization, multi-user collaboration, cloud deployment, notifications and reminders, database servers, microservices and distributed architecture."

## Clarifications

### Session 2026-12-17

- Q: Should each TaskFlow action be its own one-off terminal command that runs and then exits, or an interactive session? → A: One command per run: each action is a separate subcommand invocation (e.g. `taskflow add "Write report"`, `taskflow list`) that performs one operation and exits with a success or failure code; no interactive mode.
- Q: When the user doesn't say where to keep their tasks, where should TaskFlow store its data file by default? → A: One fixed file in the user's home folder (`~/.taskflow/tasks.json`), giving the same task list from every folder; the containing folder is created automatically if missing.
- Q: Where should TaskFlow's diagnostic logs go? → A: Quiet by default; a verbose option prints diagnostic logs to the error stream (stderr) for that run only; no log file.
- Q: Which status changes should TaskFlow allow? → A: Any change between different statuses, including reopening Completed tasks and going straight from Pending to Completed; a change to the same status or to an unknown status is rejected (FR-011, FR-012).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Capture and review tasks (Priority: P1)

A user working in a terminal records a new task by giving it a title and, if they want, a longer description. They can then list all their tasks to see what is on their plate, and open any single task to read its full details. Tasks are still there the next time they run the application.

**Why this priority**: Creating, seeing and keeping tasks is the smallest slice that makes TaskFlow useful. Every other story builds on tasks that already exist.

**Independent Test**: Create two tasks (one with a description, one without), close the application, run it again, list tasks and view each one. Both tasks appear with the details that were entered.

**Acceptance Scenarios**:

1. **Given** no tasks exist, **When** the user creates a task titled "Write report", **Then** the task is saved with a new unique ID and status Pending, and a success message shows its ID and title.
2. **Given** the user supplies a title and a description, **When** they create the task, **Then** both are saved exactly as entered (after trimming leading and trailing whitespace).
3. **Given** several tasks exist, **When** the user lists tasks, **Then** every task is shown once, ordered by ID, with its ID, title and status.
4. **Given** no tasks exist, **When** the user lists tasks, **Then** a message says there are no tasks yet and how to create one.
5. **Given** a task with ID 3 exists, **When** the user views task 3, **Then** its ID, title, description (or a note that there is none), status, creation time and last-updated time are shown.
6. **Given** tasks were created in an earlier session, **When** the user starts the application again and lists tasks, **Then** the same tasks are shown unchanged.
7. **Given** the user supplies an empty or whitespace-only title, **When** they try to create a task, **Then** no task is created and an error explains that a title is required.

---

### User Story 2 - Track progress through status changes (Priority: P2)

As work moves forward, the user marks a task as In Progress and later as Completed. If a finished task needs more work, they can move it back. The task list always shows each task's current status.

**Why this priority**: Status tracking is what turns a list of notes into a task manager, and it is where the rules about allowed state changes apply.

**Independent Test**: Create a task, move it Pending → In Progress → Completed → Pending, and check after each step that viewing and listing show the new status. Then try to set the status the task already has and an unknown status, and check that both are rejected.

**Acceptance Scenarios**:

1. **Given** a Pending task, **When** the user sets its status to In Progress, **Then** the status changes, the last-updated time changes, and a success message shows the old and new status.
2. **Given** an In Progress task, **When** the user sets its status to Completed, **Then** the status changes to Completed.
3. **Given** a Completed task, **When** the user sets its status to Pending or In Progress, **Then** the task is reopened with that status.
4. **Given** a task whose status is already In Progress, **When** the user sets it to In Progress again, **Then** nothing changes and an error says the task already has that status.
5. **Given** any task, **When** the user gives a status that is not Pending, In Progress or Completed, **Then** nothing changes and an error lists the valid statuses.

---

### User Story 3 - Correct task details (Priority: P3)

The user notices a typo in a task title or wants to add more context, so they change the title, the description, or both, without recreating the task. They can also remove a description they no longer need.

**Why this priority**: Editing improves day-to-day use but is not needed to capture or track work.

**Independent Test**: Create a task, change only its title, then only its description, then clear the description, viewing the task after each change to confirm that only the intended field changed and that ID, status and creation time stayed the same.

**Acceptance Scenarios**:

1. **Given** a task exists, **When** the user gives a new title only, **Then** the title changes and the description, status, ID and creation time stay the same.
2. **Given** a task exists, **When** the user gives a new description only, **Then** the description changes and the title stays the same.
3. **Given** a task with a description, **When** the user clears the description, **Then** the task no longer has a description.
4. **Given** a task exists, **When** the user asks to update it without giving a new title or description, **Then** nothing changes and an error says at least one field must be given.
5. **Given** a task exists, **When** the user tries to set the title to empty or whitespace only, **Then** nothing changes and an error explains that a title is required.

---

### User Story 4 - Remove tasks (Priority: P4)

The user deletes a task they created by mistake or no longer need, so it no longer clutters the list.

**Why this priority**: Deletion keeps the list tidy but is the least important part of the core flow.

**Independent Test**: Create three tasks, delete the middle one, then list tasks and try to view the deleted one. Only the other two remain, and viewing the deleted task reports that it is not found.

**Acceptance Scenarios**:

1. **Given** a task with ID 2 exists, **When** the user deletes task 2, **Then** it is removed permanently and a success message shows the ID and title that were deleted.
2. **Given** task 2 has been deleted, **When** the user creates a new task, **Then** the new task gets an ID that was never used before (ID 2 is not reused).
3. **Given** no task with ID 99 exists, **When** the user deletes task 99, **Then** nothing changes and an error says no task with that ID exists.

---

### Edge Cases

- **Unknown or invalid ID**: Viewing, updating, changing the status of or deleting a task with an ID that does not exist, or with a value that is not a positive whole number, is rejected with an error that names the ID given. No data changes.
- **First run**: If no task data file exists yet, the application behaves as if there are no tasks and creates the file when the first task is saved.
- **Damaged data file**: If the task data file exists but cannot be read as valid task data, the application stops the operation with an error that names the file and says it could not be read. It never overwrites or discards the file's contents.
- **Interrupted save**: If saving is interrupted (for example the process is killed or the disk is full), the data file afterwards holds either the full previous state or the full new state, never a partial mix.
- **Overlong input**: A title over 200 characters or a description over 2,000 characters is rejected with an error that gives the limit. It is not silently cut short.
- **Special characters**: Titles and descriptions containing quotes, non-English characters or emoji are saved and shown exactly as entered.
- **Multi-line descriptions**: Line breaks in a description are kept and shown when the task is viewed. Titles must be a single line.
- **Unknown command or missing arguments**: The application shows an error and short usage help for the commands available, and makes no changes.

## Requirements *(mandatory)*

### Functional Requirements

**Task creation and retrieval**

- **FR-001**: Users MUST be able to create a task by giving a title and, optionally, a description.
- **FR-002**: The system MUST give each new task a unique positive whole-number ID, one higher than the highest ID ever given. IDs of deleted tasks MUST NOT be reused.
- **FR-003**: New tasks MUST start with status Pending and record a creation time and a last-updated time.
- **FR-004**: Users MUST be able to list all tasks, ordered by ID, each showing ID, title and status.
- **FR-005**: Users MUST be able to view one task by ID, showing ID, title, description, status, creation time and last-updated time.

**Task modification**

- **FR-006**: Users MUST be able to change a task's title, its description, or both in one operation. Fields that are not given MUST stay unchanged.
- **FR-007**: Users MUST be able to clear a task's description.
- **FR-008**: Users MUST be able to delete a task by ID. Deletion is permanent.
- **FR-009**: Every successful change to a task (edit or status change) MUST update its last-updated time. Its creation time MUST never change.

**Status management**

- **FR-010**: A task's status MUST always be exactly one of: Pending, In Progress, Completed.
- **FR-011**: Users MUST be able to change a task's status to any of the other two statuses. The allowed transitions are:

  | From        | Allowed to             |
  |-------------|------------------------|
  | Pending     | In Progress, Completed |
  | In Progress | Pending, Completed     |
  | Completed   | Pending, In Progress   |

- **FR-012**: The system MUST reject a change to the status a task already has, and any status value outside the three allowed, with an error. The task MUST stay unchanged.
- **FR-013**: Status names MUST be accepted regardless of letter case.

**Validation**

- **FR-014**: Titles MUST be trimmed of leading and trailing whitespace, MUST NOT be empty after trimming, MUST be at most 200 characters and MUST be a single line.
- **FR-015**: Descriptions MUST be trimmed of leading and trailing whitespace and MUST be at most 2,000 characters. A description that is empty after trimming is treated as no description.
- **FR-016**: Task IDs given by the user MUST be positive whole numbers. Any other value MUST be rejected before any lookup.
- **FR-017**: An update that gives neither a new title nor a new description MUST be rejected.
- **FR-018**: Every rejected operation MUST leave all stored tasks exactly as they were.

**Persistence**

- **FR-019**: Tasks MUST be stored in a single local file in a human-readable, structured text format, so they survive between runs.
- **FR-020**: The data file MUST be created automatically on the first save if it does not exist.
- **FR-021**: Each save MUST be all-or-nothing: an interrupted save MUST NOT leave the data file partly written or corrupted.
- **FR-022**: If the data file cannot be read or contains invalid task data, the system MUST report an error naming the file and MUST NOT overwrite it.
- **FR-023**: The data file MUST record a format version so that later format changes can migrate existing data.
- **FR-024**: By default the data file MUST be `tasks.json` inside a `.taskflow` folder in the user's home folder, so every command sees the same tasks whatever folder it is run from. The folder MUST be created automatically on the first save if it does not exist. Users MUST be able to choose a different data file location for a single run, which tests and demos use to keep their data separate.

**Feedback**

- **FR-025**: Every successful change (add, update, status change and delete) MUST show a confirmation message naming the affected task (ID and title) and what changed. List and view change nothing, so they show their results without a confirmation message.
- **FR-026**: Every failed operation MUST show an error message that says what went wrong and, where possible, how to fix it (for example the valid statuses, or the length limit).
- **FR-027**: The application MUST end with a success result for successful operations and a failure result for rejected or failed ones, so scripts can tell them apart.
- **FR-028**: Error messages MUST NOT show internal technical details such as stack traces in normal use.
- **FR-029**: Users MUST be able to see built-in help that lists the available commands and how to use each.

**Interaction model**

- **FR-030**: Each run of the application MUST perform exactly one operation, chosen by a separate command (add, list, view, update, status, delete, help) with its arguments given on the same command line, and then exit. The application MUST NOT open an interactive menu or prompt, and MUST NOT wait for further input during a run.
- **FR-031**: Diagnostic logging MUST be silent by default. A verbose option MUST show diagnostic log messages for that run on the error stream (stderr), kept apart from the normal success and error messages. No log file is written. Logs MUST identify tasks by ID only and MUST NOT contain task titles or descriptions. Logs MUST NOT show the full path of the user's home folder: a location inside it is shown starting with `~` (for example `~/.taskflow/tasks.json`).

### Key Entities

- **Task**: A unit of work the user tracks. Attributes: ID (unique, positive whole number, never reused), title (required, single line, up to 200 characters), description (optional, up to 2,000 characters, may span several lines), status (Pending, In Progress or Completed), creation time and last-updated time.
- **Task Status**: The fixed set of three states a task can be in, plus the allowed transitions between them (FR-011).
- **Task Collection**: All of a user's tasks as stored in the local data file, together with the format version and the next ID to give out.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A first-time user can create, list, view, update, change the status of and delete a task, using only the built-in help, in under 5 minutes.
- **SC-002**: With 1,000 stored tasks, each command (list, view, add, update, status change, delete) finishes and shows its result in under 1 second from start to exit, measured as the median of 3 runs on the developer's machine.
- **SC-003**: Tasks created in one session are present and unchanged in the next session in 100% of test runs.
- **SC-004**: 100% of the invalid inputs listed in this spec (empty title, overlong fields, unknown ID, invalid ID, invalid or repeated status, empty update) are rejected with an explanatory message and no data change.
- **SC-005**: In a simulated interrupted save, the data file is still readable and holds either the complete old state or the complete new state in 100% of trials.
- **SC-006**: Every user story in this spec has at least one automated acceptance test, and the whole suite passes.
- **SC-007**: The full workflow (create → list → view → update → change status → delete) can be shown live in under 3 minutes, which makes TaskFlow suitable for demonstrating the Spec Kit workflow.

## Assumptions

- **Single user, single machine**: One person uses TaskFlow on one computer, and only one command runs at a time. Concurrent access from several processes is not protected against beyond the all-or-nothing save.
- **No delete confirmation**: Deletion happens straight away with no confirmation prompt, which follows from FR-030 (no waiting for input during a run). The success message names what was deleted.
- **Field limits**: The 200-character title and 2,000-character description limits are chosen defaults for a lightweight tool.
- **Times**: Times are recorded in local time with time zone information and shown in a readable form.
- **No search, filtering, sorting options, due dates, priorities, tags or undo** in this feature. The list always shows all tasks by ID.
- **Constraints carried into planning** (stated by the requester and the constitution, not decided by this spec): command-line interface only; Python 3.14.x target with dependency compatibility verified; standard library preferred; JSON as the storage file format; task model, business logic, storage and command-line interaction kept as separate parts; automated tests with pytest; logging and project-specific error types as the constitution requires.
- **Out of scope**: web frontend and REST APIs, user authentication and authorization, multi-user collaboration, cloud deployment, notifications and reminders, database servers, and microservices or distributed architecture.
