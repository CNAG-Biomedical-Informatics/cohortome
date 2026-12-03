import React from 'react';

export function UsersShell({ actions }) {
  return (
    <section id="usersTab" className="tab-panel">
      <div className="controls admin-panel">
        <header className="admin-panel-heading">
          <h3>Users</h3>
          <p>Manage accounts, roles and groups. Dataset access stays within COHORTome.</p>
        </header>
        <div id="usersCreateCard" className="dataset-picker-card"></div>
        <div id="usersStatus" className="query-status" role="status" aria-live="polite">
          Loading users...
        </div>
        <div id="usersList" onClick={actions.usersListClick} className="analysis-session-list">
          <div className="empty">No users available.</div>
        </div>
      </div>
    </section>
  );
}

export function ModelsShell({ actions }) {
  return (
    <section id="modelsTab" className="tab-panel">
      <div className="controls admin-panel">
        <header className="admin-panel-heading">
          <h3>Model providers</h3>
          <p>Configure approved endpoints. Dataset policies control what can be sent.</p>
        </header>
        <div id="modelsCreateCard" className="dataset-picker-card"></div>
        <div id="modelsStatus" className="query-status" role="status" aria-live="polite">
          Loading model providers...
        </div>
        <div id="modelsList" onClick={actions.modelsListClick} className="dataset-picker-list">
          <div className="empty">No model providers configured.</div>
        </div>
      </div>
    </section>
  );
}
