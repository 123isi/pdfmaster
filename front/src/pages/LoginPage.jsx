import React, { useState } from 'react';
import axios from 'axios';
import { Link, useNavigate } from 'react-router-dom';

const LoginPage = () => {
    const [username, setUsername] = useState('');
    const [password, setPassword] = useState('');
    const [error, setError] = useState('');
    const navigate = useNavigate();

    const handleLogin = async (e) => {
        e.preventDefault();
        setError('');

        const params = new URLSearchParams();
        params.append('username', username);
        params.append('password', password);

        try {
            const response = await axios.post('http://127.0.0.1:8000/token', params, {
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                },
            });
            
            if (response.data.access_token) {
                localStorage.setItem('token', response.data.access_token);
                // Redirect to a protected route or dashboard
                // For now, we'll just log it and clear the form
                console.log('Login successful, token:', response.data.access_token);
                alert('Login successful!');
                navigate('/'); // Or a dashboard page
            }
        } catch (err) {
            if (err.response && err.response.data && err.response.data.detail) {
                setError(err.response.data.detail);
            } else {
                setError('An unexpected error occurred. Please try again.');
            }
        }
    };

    return (
        <div className="auth-container">
            <h2>로그인</h2>
            <p className="auth-subtitle">아이디와 비밀번호를 입력해 주세요.</p>
            <form onSubmit={handleLogin} className="auth-form">
                <div className="auth-field">
                    <label className="auth-label">아이디</label>
                    <input
                        className="auth-input"
                        type="text"
                        placeholder="아이디를 입력하세요"
                        value={username}
                        onChange={(e) => setUsername(e.target.value)}
                        required
                    />
                </div>
                <div className="auth-field">
                    <label className="auth-label">비밀번호</label>
                    <input
                        className="auth-input"
                        type="password"
                        placeholder="비밀번호를 입력하세요"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        required
                    />
                </div>
                <button type="submit" className="auth-button">
                    로그인
                </button>
                {error && <p className="error-message">{error}</p>}
            </form>
            <p className="switch-link">
                아직 계정이 없나요? <Link to="/signup">회원가입</Link>
            </p>
        </div>
    );
};

export default LoginPage;
