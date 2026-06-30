<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>FrxGrum</title>
<link rel="stylesheet" href="/style.css">
</head>
<body>

<!-- ЭКРАН ВХОДА -->
<div id="auth-screen" class="auth-screen">
  <div class="auth-card">
    <div class="brand">
      <span class="brand-mark">Fx</span>
      <h1>FrxGrum</h1>
    </div>
    <p class="auth-sub">Быстрый и приватный мессенджер</p>

    <div class="auth-tabs">
      <button class="auth-tab active" data-tab="login">Вход</button>
      <button class="auth-tab" data-tab="register">Регистрация</button>
    </div>

    <form id="login-form" class="auth-form">
      <input type="text" id="login-username" placeholder="Логин" required>
      <input type="password" id="login-password" placeholder="Пароль" required>
      <button type="submit">Войти</button>
      <div class="auth-error" id="login-error"></div>
    </form>

    <form id="register-form" class="auth-form" style="display:none">
      <input type="text" id="reg-username" placeholder="Логин" required>
      <input type="text" id="reg-display" placeholder="Имя" required>
      <input type="password" id="reg-password" placeholder="Пароль" required>
      <button type="submit">Создать аккаунт</button>
      <div class="auth-error" id="reg-error"></div>
    </form>
  </div>
</div>

<!-- ОСНОВНОЙ ИНТЕРФЕЙС -->
<div id="app" class="app" style="display:none">

  <aside class="sidebar">
    <div class="sidebar-top">
      <div class="me-info" id="me-info"></div>
      <button class="icon-btn" id="new-chat-btn" title="Новый чат">＋</button>
    </div>
    <input type="text" id="user-search" class="search-input" placeholder="Поиск людей...">
    <div id="search-results" class="search-results"></div>
    <div id="chat-list" class="chat-list"></div>
  </aside>

  <main class="chat-area">
    <div id="empty-state" class="empty-state">
      <div class="empty-mark">Fx</div>
      <p>Выберите чат, чтобы начать общение</p>
    </div>

    <div id="chat-view" class="chat-view" style="display:none">
      <div class="chat-header">
        <div class="chat-header-title" id="chat-title"></div>
        <button class="icon-btn" id="chat-info-btn" title="Участники">ⓘ</button>
      </div>
      <div class="messages" id="messages"></div>
      <div class="composer">
        <input type="text" id="message-input" placeholder="Написать сообщение...">
        <button class="icon-btn" id="voice-btn" title="Голосовое сообщение">🎙️</button>
        <button class="send-btn" id="send-btn">➤</button>
      </div>
    </div>
  </main>

  <aside class="profile-panel" id="profile-panel" style="display:none">
    <button class="icon-btn close-panel" id="close-profile">✕</button>
    <div id="profile-content"></div>
  </aside>

</div>

<!-- Модалка: новая группа -->
<div id="group-modal" class="modal-overlay" style="display:none">
  <div class="modal">
    <h3>Новая группа</h3>
    <input type="text" id="group-name" placeholder="Название группы">
    <input type="text" id="group-member-search" placeholder="Добавить участников...">
    <div id="group-member-results" class="search-results"></div>
    <div id="group-selected" class="selected-members"></div>
    <div class="modal-actions">
      <button id="group-cancel" class="btn-secondary">Отмена</button>
      <button id="group-create" class="btn-primary">Создать</button>
    </div>
  </div>
</div>

<audio id="voice-player" style="display:none"></audio>

<script src="/app.js"></script>
</body>
</html>
