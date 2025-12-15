import React, { useState } from 'react';
import axios from 'axios';
import { Link, useNavigate } from 'react-router-dom';

const SignupPage = () => {
    const [username, setUsername] = useState('');
    const [password, setPassword] = useState('');
    const [error, setError] = useState('');
    const navigate = useNavigate();

    const handleSignup = async (e) => {
        e.preventDefault();
        setError('');

        const params = new URLSearchParams();
        params.append('username', username);
        params.append('password', password);

        try {
            await axios.post('http://127.0.0.1:8000/users/signup', params, {
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                },
            });
            alert('Signup successful! Please log in.');
            navigate('/login');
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
            <h2>회원가입</h2>
            <p className="auth-subtitle">새 계정을 만들어 시작해 보세요.</p>
            <form onSubmit={handleSignup} className="auth-form">
                <div className="auth-field">
                    <label className="auth-label">아이디</label>
                    <input
                        className="auth-input"
                        type="text"
                        placeholder="사용하실 아이디를 입력하세요"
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
                    가입하기
                </button>
                {error && <p className="error-message">{error}</p>}
            </form>
            <p className="switch-link">
                이미 계정이 있나요? <Link to="/login">로그인</Link>
            </p>
        </div>
    );
};

export default SignupPage;
