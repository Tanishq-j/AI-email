import React, { useEffect, useState, useCallback } from 'react';
import axios from 'axios';
import toast from 'react-hot-toast';
import {
  FolderKanban, Plus, ArrowLeft, Search, Calendar, CheckSquare, Link2
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';

const STATUS_LABELS = {
  todo: 'To Do',
  in_progress: 'In Progress',
  done: 'Done',
  blocked: 'Blocked',
};

export default function Projects() {
  const { apiBase } = useAuth();
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  // Create form state
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState('');
  const [newDesc, setNewDesc] = useState('');
  const [creating, setCreating] = useState(false);

  // Detail state
  const [selectedProject, setSelectedProject] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [taskFilter, setTaskFilter] = useState('all');

  const fetchProjects = useCallback(async () => {
    setLoading(true);
    try {
      const params = {};
      if (statusFilter) params.status = statusFilter;
      if (search.trim()) params.q = search.trim();
      const res = await axios.get(`${apiBase}/api/v1/projects`, { params });
      setProjects(res.data?.projects || []);
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Failed to load projects');
    } finally {
      setLoading(false);
    }
  }, [apiBase, statusFilter, search]);

  useEffect(() => {
    fetchProjects();
  }, [fetchProjects]);

  const openProject = async (projectId) => {
    setDetailLoading(true);
    try {
      const res = await axios.get(`${apiBase}/api/v1/projects/${projectId}`);
      setSelectedProject(res.data);
      setTaskFilter('all');
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Failed to load project details');
    } finally {
      setDetailLoading(false);
    }
  };

  const handleCreateProject = async (e) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setCreating(true);
    try {
      const res = await axios.post(`${apiBase}/api/v1/projects`, {
        name: newName.trim(),
        description: newDesc.trim() || null,
      });
      toast.success('Project created');
      setNewName('');
      setNewDesc('');
      setShowCreate(false);
      await fetchProjects();
      if (res.data?.id) {
        await openProject(res.data.id);
      }
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Failed to create project');
    } finally {
      setCreating(false);
    }
  };

  const handleTaskStatusChange = async (taskId, nextStatus) => {
    try {
      await axios.patch(`${apiBase}/api/v1/tasks/${taskId}`, { status: nextStatus });
      toast.success(`Task marked ${STATUS_LABELS[nextStatus] || nextStatus}`);
      if (selectedProject) {
        setSelectedProject((prev) => ({
          ...prev,
          tasks: (prev.tasks || []).map((t) =>
            t.id === taskId ? { ...t, status: nextStatus } : t
          ),
        }));
      }
      fetchProjects();
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Failed to update task');
    }
  };

  if (selectedProject) {
    const tasks = selectedProject.tasks || [];
    const filteredTasks = taskFilter === 'all'
      ? tasks
      : tasks.filter((t) => t.status === taskFilter);
    const scheduleItems = selectedProject.schedule_items || [];
    const sourceLinks = selectedProject.source_links || [];

    return (
      <div style={{ padding: '24px 28px', maxWidth: 1120, margin: '0 auto' }}>
        <button
          type="button"
          onClick={() => setSelectedProject(null)}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 6,
            padding: '6px 12px',
            borderRadius: 6,
            border: '1px solid var(--border)',
            background: 'var(--surface)',
            color: 'var(--text)',
            cursor: 'pointer',
            fontSize: 13,
            marginBottom: 16,
          }}
        >
          <ArrowLeft size={14} />
          Back to Projects
        </button>

        <div
          style={{
            background: 'var(--surface)',
            border: '1px solid var(--border)',
            borderRadius: 8,
            padding: 20,
            marginBottom: 20,
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
            <h1 style={{ fontSize: 20, fontWeight: 700, margin: 0 }}>{selectedProject.name}</h1>
            <span
              style={{
                fontSize: 12,
                padding: '3px 8px',
                borderRadius: 6,
                border: '1px solid var(--border)',
                background: 'var(--surface2)',
                color: 'var(--text-2)',
              }}
            >
              {selectedProject.status} · {selectedProject.creation_source}
            </span>
          </div>
          {selectedProject.description && (
            <p style={{ marginTop: 8, marginBottom: 0, color: 'var(--text-2)', fontSize: 13.5 }}>
              {selectedProject.description}
            </p>
          )}
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: 20, alignItems: 'start' }}>
          {/* Tasks */}
          <section
            style={{
              background: 'var(--surface)',
              border: '1px solid var(--border)',
              borderRadius: 8,
              padding: 20,
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
              <h2 style={{ fontSize: 15, fontWeight: 600, margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
                <CheckSquare size={16} />
                Tasks ({filteredTasks.length})
              </h2>
              <select
                aria-label="Filter tasks by status"
                value={taskFilter}
                onChange={(e) => setTaskFilter(e.target.value)}
                style={{
                  padding: '5px 10px',
                  borderRadius: 6,
                  border: '1px solid var(--border)',
                  background: 'var(--surface2)',
                  color: 'var(--text)',
                  fontSize: 12.5,
                }}
              >
                <option value="all">All statuses</option>
                <option value="todo">To Do</option>
                <option value="in_progress">In Progress</option>
                <option value="done">Done</option>
                <option value="blocked">Blocked</option>
              </select>
            </div>

            {detailLoading ? (
              <div style={{ color: 'var(--text-2)', fontSize: 13 }}>Loading tasks…</div>
            ) : filteredTasks.length === 0 ? (
              <div style={{ color: 'var(--text-2)', fontSize: 13 }}>No tasks in this view.</div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {filteredTasks.map((t) => (
                  <div
                    key={t.id}
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: 12,
                      padding: 12,
                      borderRadius: 6,
                      border: '1px solid var(--border)',
                      background: 'var(--bg)',
                    }}
                  >
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 600, fontSize: 13.5 }}>{t.title}</div>
                      <div style={{ fontSize: 12, color: 'var(--text-2)', marginTop: 3 }}>
                        Source: {t.source_type}
                        {t.due_date ? ` · Due ${new Date(t.due_date).toLocaleDateString()}` : ''}
                      </div>
                    </div>
                    <select
                      aria-label={`Status for ${t.title}`}
                      value={t.status}
                      onChange={(e) => handleTaskStatusChange(t.id, e.target.value)}
                      style={{
                        padding: '5px 8px',
                        borderRadius: 6,
                        border: '1px solid var(--border)',
                        background: 'var(--surface)',
                        color: 'var(--text)',
                        fontSize: 12.5,
                        cursor: 'pointer',
                      }}
                    >
                      <option value="todo">To Do</option>
                      <option value="in_progress">In Progress</option>
                      <option value="done">Done</option>
                      <option value="blocked">Blocked</option>
                    </select>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Schedule & Linked Sources */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
            <section
              style={{
                background: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: 8,
                padding: 20,
              }}
            >
              <h2 style={{ fontSize: 15, fontWeight: 600, margin: '0 0 12px 0', display: 'flex', alignItems: 'center', gap: 8 }}>
                <Calendar size={16} />
                Schedule ({scheduleItems.length})
              </h2>
              {scheduleItems.length === 0 ? (
                <div style={{ color: 'var(--text-2)', fontSize: 13 }}>No scheduled items yet.</div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {scheduleItems.map((s) => (
                    <div
                      key={s.id}
                      style={{
                        padding: 10,
                        borderRadius: 6,
                        border: '1px solid var(--border)',
                        background: 'var(--bg)',
                      }}
                    >
                      <div style={{ fontWeight: 600, fontSize: 13 }}>{s.title}</div>
                      <div style={{ fontSize: 12, color: 'var(--text-2)', marginTop: 2 }}>
                        {new Date(s.scheduled_for).toLocaleString()}
                        {s.duration_minutes ? ` · ${s.duration_minutes} min` : ''}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section
              style={{
                background: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: 8,
                padding: 20,
              }}
            >
              <h2 style={{ fontSize: 15, fontWeight: 600, margin: '0 0 12px 0', display: 'flex', alignItems: 'center', gap: 8 }}>
                <Link2 size={16} />
                Linked Sources ({sourceLinks.length})
              </h2>
              {sourceLinks.length === 0 ? (
                <div style={{ color: 'var(--text-2)', fontSize: 13 }}>No linked inbound items.</div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {sourceLinks.map((l) => (
                    <div
                      key={l.id}
                      style={{
                        padding: 10,
                        borderRadius: 6,
                        border: '1px solid var(--border)',
                        background: 'var(--bg)',
                        fontSize: 12.5,
                      }}
                    >
                      <div style={{ fontWeight: 600 }}>
                        {l.source_type}: {l.source_reference?.subject || l.source_reference?.external_id || l.id}
                      </div>
                      <div style={{ color: 'var(--text-2)', marginTop: 2 }}>
                        Confidence: {l.mapping_confidence ?? '—'} · {new Date(l.mapped_at).toLocaleDateString()}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div style={{ padding: '24px 28px', maxWidth: 1120, margin: '0 auto' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 20 }}>
        <h1 style={{ fontSize: 20, fontWeight: 700, margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
          <FolderKanban size={20} />
          Projects & Tasks
        </h1>
        <button
          type="button"
          onClick={() => setShowCreate((v) => !v)}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 6,
            padding: '8px 14px',
            borderRadius: 8,
            border: 'none',
            background: 'var(--primary)',
            color: '#ffffff',
            fontWeight: 600,
            fontSize: 13,
            cursor: 'pointer',
          }}
        >
          <Plus size={15} />
          New Project
        </button>
      </div>

      {showCreate && (
        <form
          onSubmit={handleCreateProject}
          style={{
            background: 'var(--surface)',
            border: '1px solid var(--border)',
            borderRadius: 8,
            padding: 18,
            marginBottom: 20,
            display: 'flex',
            flexDirection: 'column',
            gap: 12,
          }}
        >
          <div>
            <label htmlFor="new-project-name" style={{ display: 'block', fontSize: 12.5, fontWeight: 600, marginBottom: 4 }}>
              Project Name
            </label>
            <input
              id="new-project-name"
              type="text"
              required
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="e.g. Q1 Security Review"
              style={{
                width: '100%',
                padding: '8px 10px',
                borderRadius: 6,
                border: '1px solid var(--border)',
                background: 'var(--bg)',
                color: 'var(--text)',
                fontSize: 13.5,
              }}
            />
          </div>
          <div>
            <label htmlFor="new-project-desc" style={{ display: 'block', fontSize: 12.5, fontWeight: 600, marginBottom: 4 }}>
              Description (optional)
            </label>
            <textarea
              id="new-project-desc"
              rows={2}
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
              placeholder="Brief scope or summary"
              style={{
                width: '100%',
                padding: '8px 10px',
                borderRadius: 6,
                border: '1px solid var(--border)',
                background: 'var(--bg)',
                color: 'var(--text)',
                fontSize: 13.5,
              }}
            />
          </div>
          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              style={{
                padding: '7px 14px',
                borderRadius: 6,
                border: '1px solid var(--border)',
                background: 'var(--surface)',
                color: 'var(--text)',
                fontSize: 13,
                cursor: 'pointer',
              }}
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={creating}
              style={{
                padding: '7px 14px',
                borderRadius: 6,
                border: 'none',
                background: 'var(--primary)',
                color: '#ffffff',
                fontWeight: 600,
                fontSize: 13,
                cursor: 'pointer',
              }}
            >
              {creating ? 'Creating…' : 'Create Project'}
            </button>
          </div>
        </form>
      )}

      {/* Filters */}
      <div style={{ display: 'flex', gap: 12, marginBottom: 18 }}>
        <div style={{ position: 'relative', flex: 1 }}>
          <Search size={14} style={{ position: 'absolute', left: 10, top: 10, color: 'var(--text-3)' }} />
          <input
            type="text"
            aria-label="Search projects"
            placeholder="Search projects by name…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{
              width: '100%',
              padding: '8px 10px 8px 30px',
              borderRadius: 6,
              border: '1px solid var(--border)',
              background: 'var(--surface)',
              color: 'var(--text)',
              fontSize: 13,
            }}
          />
        </div>
        <select
          aria-label="Filter projects by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          style={{
            padding: '8px 12px',
            borderRadius: 6,
            border: '1px solid var(--border)',
            background: 'var(--surface)',
            color: 'var(--text)',
            fontSize: 13,
          }}
        >
          <option value="">All statuses</option>
          <option value="active">Active</option>
          <option value="archived">Archived</option>
        </select>
      </div>

      {/* Projects Grid */}
      {loading ? (
        <div style={{ color: 'var(--text-2)', fontSize: 13.5 }}>Loading projects…</div>
      ) : projects.length === 0 ? (
        <div
          style={{
            background: 'var(--surface)',
            border: '1px solid var(--border)',
            borderRadius: 8,
            padding: 24,
            color: 'var(--text-2)',
            fontSize: 13.5,
          }}
        >
          No projects found. Projects are automatically created from actionable messages or via New Project.
        </div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: 16 }}>
          {projects.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => openProject(p.id)}
              style={{
                textAlign: 'left',
                background: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: 8,
                padding: 18,
                cursor: 'pointer',
                color: 'var(--text)',
                display: 'flex',
                flexDirection: 'column',
                gap: 8,
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                <span style={{ fontWeight: 600, fontSize: 15 }}>{p.name}</span>
                <span
                  style={{
                    fontSize: 11.5,
                    padding: '2px 7px',
                    borderRadius: 6,
                    border: '1px solid var(--border)',
                    background: 'var(--surface2)',
                    color: 'var(--text-2)',
                  }}
                >
                  {p.status}
                </span>
              </div>
              {p.description && (
                <div style={{ fontSize: 13, color: 'var(--text-2)', lineHeight: 1.4 }}>
                  {p.description.length > 110 ? `${p.description.slice(0, 110)}…` : p.description}
                </div>
              )}
              <div style={{ fontSize: 12.5, color: 'var(--text-2)', marginTop: 'auto', paddingTop: 6 }}>
                {p.open_task_count} open task{p.open_task_count === 1 ? '' : 's'} · {p.upcoming_schedule_count} upcoming
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
