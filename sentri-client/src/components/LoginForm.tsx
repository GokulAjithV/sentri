import React, { useState } from 'react';
import { Lock, Loader2, Send, Eye, EyeOff } from 'lucide-react';
import { API_URL } from '../config';
import './ChatWindow.css';

export function LoginForm( { onLogin }: { onLogin: (token: string) => void }) {
    const [password, setPassword] = useState('')
    const [error, setError] = useState('')
    const [submitting, setSubmitting] = useState(false)
    const [showPassword, setShowPassword] = useState(false)

    const submit = async (e: React.SubmitEvent) => {
        e.preventDefault();
        setSubmitting(true);
        setError('');
        try{
            const res = await fetch(`${API_URL}/api/auth/login`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ password })
            });
            if (res.status === 401) throw new Error('Incorrect Password')
            if (!res.ok) throw new Error(`Login failed (${res.status})`);
            const data = await res.json();
            onLogin(data.access_token);
        } catch (err: any) {
            setError(err.message || 'Login Failed.');
        } finally {
            setSubmitting(false);
            setShowPassword(false);
            setPassword(''); // shouldn't keep the password in memory 
        }
    };

    return (
        <div className='chat-container'>
            <div className='empty-state'>
                <Lock className='empty-icon' size={48}/>
                <h2>Sign in to Explore</h2>
                <form onSubmit={submit} style={{ display: 'flex', gap: 8, marginTop: 16 }}>
                    <div className='password-box'>
                        <input 
                            type={showPassword ? "text" : "password"}
                            className='chat-input'
                            placeholder='Password'
                            aria-label="Password"
                            autoComplete='current-password'
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            autoFocus
                            disabled={submitting}
                        />
                        <button
                            type='button'
                            className='password-toggle'
                            onClick={() => setShowPassword(prev => !prev) }
                            aria-label={showPassword ? "Hide password" : "Show password"}
                            disabled={submitting}
                        >
                            {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                        </button>
                    </div>
                    <button type='submit' className='send-button' disabled={!password || submitting}>
                        {submitting ? <Loader2 className='spinner' size={20} /> : <Send size={20} />}
                    </button>
                </form>
                {error && <p style={{ color: '#fca5a5', marginTop: 12 }}>{error}</p>}
            </div>
        </div>
    );
}

