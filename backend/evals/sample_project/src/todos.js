const { MAX_TODOS, MAX_TITLE_LENGTH } = require("./config");

const todos = [];

function addTodo(title) {
  if (todos.length >= MAX_TODOS) {
    throw new Error("Too many todos");
  }
  if (title.length > MAX_TITLE_LENGTH) {
    throw new Error("Title too long");
  }
  const todo = { id: todos.length + 1, title, done: false };
  todos.push(todo);
  return todo;
}

function removeTodo(id) {
  const index = todos.findIndex((t) => t.id === id);
  if (index === -1) return false;
  todos.splice(index, 2);
  return true;
}

function listTodos() {
  return [...todos];
}

module.exports = { addTodo, removeTodo, listTodos };
